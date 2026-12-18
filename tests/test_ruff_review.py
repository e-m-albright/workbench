"""Replay a read-only Ruff review. No credentials, package installs or registry traffic."""

import json
import runpy
import socket
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import test_advisory
import test_maintenance
import test_maintenance_replay
import test_ruff_proof as proof
import yaml

ROOT = Path(__file__).parents[1]
pilot = test_advisory.pilot
api = test_advisory.api
gate = test_maintenance.gate
release = proof.release


def test_ruff_has_separate_read_only_evidence_and_no_path_to_publication():
    github = ROOT / ".github"
    entries = yaml.safe_load((github / "dependabot.yml").read_text())["updates"]
    uv = next(r for r in entries if r["package-ecosystem"] == "uv")
    assert uv["cooldown"]["default-days"] >= 14
    group = uv["groups"]
    assert next(iter(group)) == "ruff-patch"
    assert group["ruff-patch"] == {
        "patterns": ["ruff"],
        "dependency-type": "development",
        "update-types": ["patch"],
    }
    assert "ruff" in group["python-tooling"]["exclude-patterns"]
    flow = yaml.safe_load((github / "workflows/ruff-review.yml").read_text())
    assert flow[True] == {
        "workflow_run": {
            "workflows": ["CI"],
            "types": ["completed"],
            "branches": ["dependabot/uv/ruff-patch-*"],
        }
    }
    assert set(flow["permissions"].values()) == {"read"}
    (job,) = flow["jobs"].values()
    for key in ("environment", "permissions", "outputs"):
        assert key not in job
    for literal in (
        "github.event.workflow_run.actor.id == 49699333",
        "github.run_attempt == '1'",
        "github.event.workflow_run.workflow_id == 314057458",
        "github.event.workflow_run.head_repository.id == github.event.repository.id",
    ):
        assert literal in job["if"]
    checkout, run = job["steps"]
    assert checkout["with"]["ref"] == "${{ github.sha }}"
    assert not checkout["with"]["persist-credentials"]
    assert set(checkout["with"]["sparse-checkout"].split()) == {
        "scripts/" + n + ".py" for n in ("advisory", "maintenance", "ruff_proof", "ruff_review")
    }
    assert run["run"] == 'python3 -IB scripts/ruff_review.py >> "$GITHUB_STEP_SUMMARY"'
    assert all(
        word not in str(flow)
        for word in ["secrets.", "merge", "cache@", "download-artifact", "MAINTENANCE_STAGE"]
    )


@pytest.mark.parametrize(
    "change",
    [
        "pass",
        "head",
        "trigger",
        "signature",
        "extra",
        "group",
        "mode",
        "stale",
        "advisory",
        "reviewed",
        "malware",
        "advisory-down",
        "advisory-invalid",
        "changed-during-lookup",
        "age",
        "provider",
        "manifest",
    ],
)
def test_report_is_bound_to_the_original_verified_proposal(
    change, gate, pilot, api, release, monkeypatch, capsys
):
    pr, commit, run, _ = api
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    for ref in ("base", "head"):
        pr[ref]["repo"] = pr[ref]["repo"] | {"id": 1301838732}
    monkeypatch.setenv("GITHUB_REPOSITORY_ID", "1301838732")
    monkeypatch.setenv("TRIGGER_ID", str(run["id"]) if change != "trigger" else "999")
    monkeypatch.setenv("STAGE", "merge")
    pr["head"]["ref"] = (
        "dependabot/uv/ruff-patch-0123abc"
        if change != "group"
        else "dependabot/uv/python-tooling-example"
    )
    pr["changed_files"] = 1
    commit["files"] = [{"filename": "uv.lock", "status": "modified", "changes": 40}]
    if change == "signature":
        commit["commit"]["verification"]["verified"] = False
    if change == "advisory":
        release["vulnerabilities"] = [{"id": "synthetic"}]
    if change == "age":
        release["urls"][0]["upload_time_iso_8601"] = "2026-01-20T00:00:00Z"
    before, after = proof.files(proof.OLD), proof.files(proof.NEW)
    if change == "manifest":
        after["pyproject.toml"] += b"# changed"
    extra = {}
    test_maintenance_replay._tree(extra, base, before)
    test_maintenance_replay._tree(extra, head, after)
    tree = extra[f"/git/trees/{head}"]["tree"]
    if change == "extra":
        tree[0]["sha"] = "d" * 40
    if change == "mode":
        tree[-1]["mode"] = "100755"
    raw = pilot.github

    def github(path):
        return extra[path] if path in extra else raw(path)

    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setattr(socket, "create_connection", lambda *_: pytest.fail("unexpected network"))
    monkeypatch.setitem(gate, "api", pilot)
    monkeypatch.setitem(sys.modules, "maintenance", type("Trusted", (), gate))
    ns = runpy.run_path(str(ROOT / "scripts/ruff_review.py"))["main"].__globals__

    def fetch(version):
        assert version == proof.NEW
        if change == "provider":
            raise RuntimeError("untrusted upstream detail")
        if change == "head":
            pr["head"]["sha"] = "e" * 40
        if change == "stale":
            pr["base"]["sha"] = "f" * 40
        return json.dumps(release).encode()

    lookups = []

    def advisory(host, path, token):
        parts = urlsplit(path)
        assert (host, parts.path, token) == ("api.github.com", "/advisories", "fixture")
        query = parse_qs(parts.query, strict_parsing=True)
        (kind,) = query.pop("type")
        assert query == {"ecosystem": ["pip"], "affects": ["ruff@" + proof.NEW], "per_page": ["1"]}
        lookups.append(kind)
        if change == kind:
            return [{"summary": "untrusted content"}]
        if change == "advisory-down":
            raise OSError("untrusted details")
        if change == "advisory-invalid":
            return {}
        if change == "changed-during-lookup" and kind == "malware":
            pr["head"]["sha"] = "e" * 40
        return []

    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(pilot, "request", advisory)
    monkeypatch.setitem(ns, "release_record", fetch)
    code = ns["main"](now=proof.NOW)
    report, err = capsys.readouterr()
    assert "untrusted" not in report + err
    if change in ("pass", "malware", "changed-during-lookup"):
        assert lookups == ["reviewed", "malware"]
    elif change in ("reviewed", "advisory-down", "advisory-invalid"):
        assert lookups == ["reviewed"]
    elif change == "advisory":
        assert lookups == []
    if change == "pass":
        assert "malware" in report
        assert code == 0 and "matched" in report and head in report and "publisher" in report
    else:
        assert code == 1 and "Held" in report


@pytest.mark.parametrize("status", [200, 301, 403])
def test_registry_lookup_is_fixed_bounded_and_unauthenticated(monkeypatch, status):
    ns = runpy.run_path(str(ROOT / "scripts/ruff_review.py"))
    calls = []

    class Connection:
        def __init__(self, host, timeout):
            assert host == "pypi.org" and timeout == 12

        def request(self, method, path, headers):
            calls.append((method, path, headers))

        def getresponse(self):
            self.status = status
            return self

        def getheader(self, name, default):
            assert name == "Content-Type"
            return "application/json"

        def read(self, limit):
            assert status == 200 and limit == 512_001
            return b"{}"

        def close(self):
            pass

    monkeypatch.setattr(ns["http"].client, "HTTPSConnection", Connection)
    monkeypatch.setenv("GH_TOKEN", "never-forward")
    if status == 200:
        assert ns["release_record"]("1.2.3") == b"{}"
    else:
        with pytest.raises(ValueError):
            ns["release_record"]("1.2.3")
    with pytest.raises(ValueError):
        ns["release_record"]("1.2.3/extra")
    assert calls == [("GET", "/pypi/ruff/1.2.3/json", {"User-Agent": "workbench-review"})]

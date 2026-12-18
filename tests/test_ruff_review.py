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


def _nested_files(version, minimum):
    files = proof.files(version)
    files["pyproject.toml"] = proof.MANIFEST.replace(
        b'["ruff>=1"]', f'[\n    "ruff>={minimum}",\n]'.encode()
    )
    files["uv.lock"] += (
        "[package.metadata.requires-dev]\ndev = [\n"
        f'    {{ name = "ruff", specifier = ">={minimum}" }},\n]\n'
    ).encode()
    return files


@pytest.mark.parametrize(
    "change",
    [
        "pass",
        "lock-only",
        "root-file",
        "extra-file",
        "truncated",
        "symlink",
        "other-job",
        "wrong-workflow",
        "root-policy",
        "no-join",
        "floor-only",
        "floor-mismatch",
        "altered-manifest",
        "altered-lock",
        "grouped",
        "different-repo",
        "unknown-repo",
        "missing-file",
        "redirected",
        "young",
        "recheck",
    ],
)
def test_nested_project_evidence(change, gate, pilot, api, release, monkeypatch, capsys):
    pr, commit, run, checks = api
    monkeypatch.setenv("GITHUB_REPOSITORY_ID", "402535870")
    monkeypatch.setenv("TRIGGER_ID", str(run["id"]))
    monkeypatch.setenv("GH_TOKEN", "fixture")
    for ref in ("head", "base"):
        pr[ref]["repo"] = pr[ref]["repo"] | {"id": 402535870}
    if change == "different-repo":
        pr["head"]["repo"]["id"] = 1301838732
    if change == "unknown-repo":
        monkeypatch.setenv("GITHUB_REPOSITORY_ID", "1")
    branch = "dependabot/uv/cli/ruff-patch-0123abcd"
    pr["head"]["ref"] = branch if change != "grouped" else "dependabot/uv/cli/tools-123"
    run["workflow_id"] = 245255570 if change != "wrong-workflow" else 314057458
    if change == "no-join":
        run["pull_requests"] = []
    names = ["lint", "cli", "gitleaks"]
    if change == "other-job":
        names[-1] = "check"
    rows = [check | {"name": name} for name, check in zip(names, checks[:3], strict=True)]
    original = pilot.github
    jobs_path = "/actions/runs/12/attempts/1/jobs?per_page=10"
    old_jobs = original(jobs_path)["jobs"][::-1][:3]
    jobs = [job | {"name": name} for name, job in zip(names, old_jobs, strict=True)]
    head, base = pr["head"]["sha"], pr["base"]["sha"]
    responses = {}
    if change != "root-policy":
        responses[jobs_path] = {"total_count": 3, "jobs": jobs}
        responses[f"/commits/{head}/check-runs?filter=all&per_page=100"] = {
            "total_count": 3,
            "check_runs": rows,
        }
    before = _nested_files(proof.OLD, "1.2.7")
    after = _nested_files(proof.NEW, "1.2.7" if change == "lock-only" else proof.NEW)
    if change == "altered-manifest":
        after["pyproject.toml"] += b"\n[tool.extra]\n"
    if change == "floor-mismatch":
        after["uv.lock"] = after["uv.lock"].replace(b">=1.2.10", b">=1.2.11")
    if change == "floor-only":
        after = _nested_files(proof.OLD, proof.NEW)
    if change == "altered-lock":
        after["uv.lock"] += b"\n# hidden change\n"
    paths = ["cli/uv.lock"]
    if change not in {"lock-only", "missing-file"}:
        paths.append("cli/pyproject.toml")
    pr["changed_files"] = len(paths)
    commit["files"] = [{"filename": path, "status": "modified"} for path in paths]
    for rev, subtree, pair in ((base, "1" * 40, before), (head, "2" * 40, after)):
        test_maintenance_replay._tree(responses, subtree, pair)
        responses[f"/git/trees/{rev}"] = {
            "truncated": False,
            "tree": [
                {"path": "cli", "sha": subtree, "mode": "040000", "type": "tree"},
                {"path": "bin", "sha": "3" * 40, "mode": "040000", "type": "tree"},
            ],
        }
    root = responses[f"/git/trees/{head}"]
    if change == "root-file":
        root["tree"][1]["sha"] = "4" * 40
    if change == "symlink":
        root["tree"][0]["mode"] = "120000"
    if change == "truncated":
        root["truncated"] = True
    if change == "redirected":
        root["tree"][0]["sha"] = "../main"
    if change == "extra-file":
        responses["/git/trees/" + "2" * 40]["tree"][0]["sha"] = "5" * 40
    if change == "young":
        release["urls"][0]["upload_time_iso_8601"] = "2026-01-20T00:00:00Z"

    def github(path):
        return responses[path] if path in responses else original(path)

    def advisories(host, path, token):
        assert host == "api.github.com" and path.startswith("/advisories?")
        if change == "recheck":
            rows[0]["conclusion"] = "failure"
        return []

    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setattr(pilot, "request", advisories)
    monkeypatch.setattr(socket, "create_connection", lambda *_: pytest.fail("unexpected network"))
    monkeypatch.setitem(gate, "api", pilot)
    monkeypatch.setitem(sys.modules, "maintenance", type("Trusted", (), gate))
    ns = runpy.run_path(str(ROOT / "scripts/ruff_review.py"))["main"].__globals__
    monkeypatch.setitem(ns, "release_record", lambda _: json.dumps(release).encode())
    result = ns["main"](now=proof.NOW)
    report = capsys.readouterr().out
    if change in ("pass", "lock-only"):
        assert result == 0 and "No approval or merge" in report
        assert ("development minimum" in report) == (change == "pass")
    else:
        assert result == 1 and "Held" in report


@pytest.mark.parametrize("directory", ["", "src"])
@pytest.mark.parametrize(
    "change",
    [
        "pass",
        "wrong-id",
        "wrong-path",
        "other-workflow",
        "bad-check",
        "public",
        "other-branch",
        "extra",
        "no-jobs",
        "duplicate",
        "bad-directory",
        "changed",
        "override",
    ],
)
def test_bound_project_report(directory, change, gate, pilot, api, release, monkeypatch, capsys):
    pr, commit, run, checks = api
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    prefix = directory + "/" if directory else ""
    names = ["Unit tests"] if directory else ["Static analysis", "Unit tests"]
    policy = {"repository": 1, "workflow": 42, "directory": directory, "jobs": names}
    if change == "wrong-id":
        policy["repository"] = 2
    if change == "no-jobs":
        policy["jobs"] = []
    if change == "duplicate":
        policy["jobs"] = names * 2
    if change == "bad-directory":
        policy["directory"] = "../src"
    if change == "override":
        monkeypatch.setenv("GITHUB_REPOSITORY_ID", "1301838732")
        policy["repository"] = 1301838732
        for ref in ("base", "head"):
            pr[ref]["repo"] = pr[ref]["repo"] | {"id": 1301838732}
    monkeypatch.setenv("RUFF_PROJECT", json.dumps(policy))
    monkeypatch.setenv("TRIGGER_ID", str(run["id"]))
    pr["head"]["ref"] = "dependabot/uv/" + prefix + "ruff-patch-0123abcd"
    if change == "other-branch":
        pr["head"]["ref"] = "dependabot/uv/tools-0123abcd"
    commit["files"] = [{"filename": prefix + "uv.lock", "status": "modified"}]
    run["path"] = ".github/workflows/checks.yml" if change != "wrong-path" else "ci.yml"
    run["workflow_id"] = 42 if change != "other-workflow" else 12
    original = pilot.github
    responses = {"": pr["base"]["repo"] | {"private": change != "public"}}
    jobs_path = "/actions/runs/12/attempts/1/jobs?per_page=10"
    jobs = original(jobs_path)["jobs"][::-1]
    count = len(names)
    rows = [checks[i] | {"name": name} for i, name in enumerate(names)]
    if change == "bad-check":
        rows[-1]["name"] = "Unrelated"
    responses[jobs_path] = {
        "total_count": count,
        "jobs": [jobs[i] | {"name": name} for i, name in enumerate(names)],
    }
    responses[f"/commits/{head}/check-runs?filter=all&per_page=100"] = {
        "total_count": count,
        "check_runs": rows,
    }
    for rev, subtree, version in ((base, "1" * 40, proof.OLD), (head, "2" * 40, proof.NEW)):
        test_maintenance_replay._tree(
            responses, subtree if directory else rev, proof.files(version)
        )
        if directory:
            responses[f"/git/trees/{rev}"] = {
                "truncated": False,
                "tree": [{"path": directory, "mode": "040000", "type": "tree", "sha": subtree}],
            }
    if change == "extra":
        responses[f"/git/trees/{head}"]["tree"].append(
            {"path": "other", "sha": "3" * 40, "mode": "100644", "type": "blob"}
        )

    def github(path):
        return responses[path] if path in responses else original(path)

    def advisories(host, path, token):
        assert host == "api.github.com" and path.startswith("/advisories?")
        if change == "changed":
            rows[0]["conclusion"] = "failure"
        return []

    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setattr(pilot, "request", advisories)
    monkeypatch.setattr(socket, "create_connection", lambda *_: pytest.fail("unexpected network"))
    monkeypatch.setitem(gate, "api", pilot)
    monkeypatch.setitem(sys.modules, "maintenance", type("Trusted", (), gate))
    ns = runpy.run_path(str(ROOT / "scripts/ruff_review.py"))["main"].__globals__
    monkeypatch.setitem(ns, "release_record", lambda _: json.dumps(release).encode())
    result = ns["main"](now=proof.NOW)
    report = capsys.readouterr().out
    if change == "pass":
        assert result == 0 and "No approval or merge" in report
    else:
        assert result == 1 and "Held" in report

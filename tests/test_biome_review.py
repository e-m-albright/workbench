"""Private development patch reports using synthetic CI, build and registry evidence."""

import json
import os
import runpy
import socket
import sys
from pathlib import Path

import pytest
import test_advisory
import test_biome_proof
import test_maintenance
import test_maintenance_replay

ROOT = Path(__file__).parents[1]
pilot = test_advisory.pilot
api = test_advisory.api
gate = test_maintenance.gate
proof = test_biome_proof.proof
proposal = test_biome_proof.proposal


@pytest.mark.parametrize(
    "change",
    [
        "pass",
        *(
            "review-" + case
            for case in (
                "ok",
                "wrong-run",
                "bad-proof",
                "tampered-version",
                "new-advisory",
                "key-in-proof",
                "disabled",
                "second-veto",
                "expired",
                "merge",
                "bad-key",
                "other-head",
                "wrong-policy",
                "replaced-build",
                "build-after-first",
                "retry-after-second",
                "veto",
            )
        ),
        "missing",
        "pending",
        "failed",
        "wrong-app",
        "wrong-build",
        "wrong-slug",
        "stale-ref",
        "wrong-number",
        "missing-ref",
        "duplicate",
        "extra-job",
        "wrong-sha",
        "other-suite",
        "wrong-workflow",
        "run-attempt",
        "second-build",
        "public",
        "configuration",
        "override",
        "empty-jobs",
        "other-repo",
        "branch",
        "trigger",
        "signature",
        "extra-file",
        "extra-byte",
        "malware",
        "advanced",
    ],
)
def test_private_report(change, api, pilot, gate, proposal, proof, monkeypatch, capsys, tmp_path):
    pr, commit, run, checks = api
    before, after, _, _, signed = proposal
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    jobs_path = "/actions/runs/12/attempts/1/jobs?per_page=10"
    evidence_path = f"/commits/{head}/check-runs?filter=all&per_page=100"
    original = pilot.github
    jobs = original(jobs_path)["jobs"][::-1][:5]
    rows = checks[:5]
    app = {"id": 12345, "slug": "preview-build"}
    config = {
        "repository": 1,
        "workflow": 44,
        "jobs": [job["name"] for job in jobs],
        "build": {"id": app["id"], "slug": app["slug"], "name": "Build preview"},
    }
    build = {
        "app": app,
        "name": "Build preview",
        "head_sha": head,
        "status": "completed",
        "conclusion": "success",
        "check_suite": {"id": 99},
        "id": 901,
        "url": "https://api.github.com/repos/octocat/hello-world/check-runs/901",
    }
    build["pull_requests"] = [{"number": 7, "base": dict(pr["base"]), "head": dict(pr["head"])}]
    if change == "stale-ref":
        build["pull_requests"][0]["base"]["sha"] = "e" * 40
    if change == "wrong-number":
        build["pull_requests"][0]["number"] = 27
    if change == "missing-ref":
        build["pull_requests"] = []
    run["workflow_id"] = 44 if change != "wrong-workflow" else 45
    pr["head"]["ref"] = "dependabot/npm_and_yarn/biome-patch-example"
    if change == "branch":
        pr["head"]["ref"] = "dependabot/other"
    if change == "signature":
        commit["commit"]["verification"]["verified"] = False
    if change == "wrong-app":
        app["id"] = 15368
    if change == "wrong-slug":
        app["slug"] = "other"
    if change == "wrong-sha":
        build["head_sha"] = base
    if change == "wrong-build":
        build["name"] = "Other"
    if change == "other-suite":
        build["check_suite"] = {"id": run["check_suite_id"]}
    if change == "pending":
        build["status"] = "queued"
    if change == "failed":
        build["conclusion"] = "failure"
    if change == "run-attempt":
        run["run_attempt"] = 2
    if change != "missing":
        rows.insert(2, build)
    if change == "duplicate":
        rows.append(build)
    if change == "extra-job":
        rows.append(checks[-1])
    if change == "configuration":
        config["write"] = True
    if change == "empty-jobs":
        config["jobs"] = []
    if change == "other-repo":
        config["repository"] = 5
    if change == "override":
        config["repository"] = 1301838732
        for ref in ("head", "base"):
            pr[ref]["repo"] = pr[ref]["repo"] | {"id": 1301838732}
    if change == "extra-file":
        commit["files"].append({"filename": "other", "status": "added"})
    if change == "extra-byte":
        after["pnpm-lock.yaml"] += b" "
    extra = {
        "": pr["base"]["repo"] | {"private": change != "public"},
        jobs_path: {"total_count": len(jobs), "jobs": jobs},
        evidence_path: {"total_count": len(rows), "check_runs": rows},
    }
    test_maintenance_replay._tree(extra, base, before)
    test_maintenance_replay._tree(extra, head, after)
    monkeypatch.setenv("GITHUB_REPOSITORY_ID", "1301838732" if change == "override" else "1")
    monkeypatch.setenv("BIOME_PROJECT", json.dumps(config))
    monkeypatch.setenv("TRIGGER_ID", "444" if change == "trigger" else str(run["id"]))
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setenv("STAGE", "merge")

    def github(path):
        if signed and path == "/git/ref/heads/main" and change == "advanced":
            return {"object": {"sha": "f" * 40}}
        if signed and path == evidence_path and change == "second-build":
            build.update(id=902, url=build["url"][:-3] + "902")
        return extra[path] if path in extra else original(path)

    def advisory(host, path, token):
        assert host == "api.github.com" and path.startswith("/advisories?") and token == "fixture"
        return [{"id": "untrusted"}] if change == "malware" and "type=malware" in path else []

    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setattr(pilot, "request", advisory)
    monkeypatch.setattr(socket, "create_connection", lambda *_: pytest.fail("unexpected network"))
    monkeypatch.setitem(gate, "api", pilot)
    monkeypatch.setitem(sys.modules, "biome_proof", proof)
    monkeypatch.setitem(sys.modules, "maintenance", type("Trusted", (), gate))
    ns = runpy.run_path(str(ROOT / "scripts/biome_review.py"))
    if change.startswith("review-"):
        return replay_reviews(
            ns, change[7:], pilot, monkeypatch, tmp_path, capsys, build, run, signed
        )
    code = ns["main"]()
    report = capsys.readouterr().out
    assert "untrusted" not in report
    if change == "pass":
        assert len(signed) == 11 and code == 0 and "No approval or merge" in report
    else:
        assert code == 1 and "Held" in report
        if change not in {"second-build", "advanced", "malware"}:
            assert not signed


def replay_reviews(ns, change, pilot, monkeypatch, tmp_path, capsys, build, run, signed):
    output = tmp_path / "proof"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_RUN_ID", "1301")
    monkeypatch.setenv("BIOME_REVIEW_STAGE", "review")
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    if change == "key-in-proof":
        monkeypatch.setenv("GEMINI_API_KEY", "fixture")
        assert ns["main"]("prove") == 1 and not output.exists() and not signed
        return
    assert ns["main"]("prove") == 0
    assert len(signed) == 11
    fields = dict(row.split("=", 1) for row in output.read_text().splitlines())
    assert set(fields) == {"head", "issued", "receipt", "previous"}
    assert len(fields["receipt"]) == 64
    previous = json.loads((ROOT / "package.json").read_text())["devDependencies"]["@biomejs/biome"]
    major_minor, patch = previous.rsplit(".", 1)
    assert fields["previous"] == previous
    monkeypatch.setenv("BIOME_PREVIOUS", previous)
    github = pilot.github

    def metadata_only(path):
        if path.startswith(("/git/blobs/", "/git/trees/")) or path.endswith(run["head_sha"]):
            pytest.fail("candidate data read by the paid reviewer")
        return github(path)

    monkeypatch.setattr(pilot, "github", metadata_only)
    monkeypatch.setenv("VERIFIED_HEAD", fields["head"])
    monkeypatch.setenv("PROOF_TIME", fields["issued"])
    monkeypatch.setenv("BIOME_RECEIPT", fields["receipt"])
    for name, prefix in (("OPENAI", "sk-"), ("GEMINI", "AIza")):
        monkeypatch.setenv(name + "_MODEL", name.lower() + "-fixture")
        monkeypatch.setenv(name + "_API_KEY", prefix + "f" * 22)
    calls = []
    original = pilot.request

    def request(host, path, key, payload=None):
        if host == "api.github.com":
            if change == "new-advisory":
                return [{"id": "untrusted"}]
            return original(host, path, key)
        calls.append(host)
        user = json.loads(payload["messages"][1]["content"])
        assert user == {
            "development_tool": "@biomejs/biome",
            "from": previous,
            "to": f"{major_minor}.{int(patch) + 1}",
            "checks_passed": 5,
            "independent_build": True,
            "exact_reconstruction": True,
            "known_advisories": 0,
            "minimum_release_age_days": 14,
            "verified_artifacts": 11,
            "verified_publisher": True,
        }
        assert "octocat" not in json.dumps(payload) and "untrusted" not in json.dumps(payload)
        if change == "build-after-first":
            build["id"] += 1
        if change == "retry-after-second" and len(calls) == 2:
            run["run_attempt"] = 2
        risk = (
            "hold" if change == "veto" or (change == "second-veto" and len(calls) == 2) else "clear"
        )
        msg = {"role": "assistant", "content": json.dumps({"risk": risk})}
        return {"model": payload["model"], "choices": [{"finish_reason": "stop", "message": msg}]}

    monkeypatch.setattr(pilot, "request", request)
    policy = json.loads(os.environ["BIOME_PROJECT"])
    policy["jobs"].reverse()
    changes = {
        "disabled": ("BIOME_REVIEW_STAGE", ""),
        "tampered-version": ("BIOME_PREVIOUS", "1.0.2"),
        "wrong-run": ("GITHUB_RUN_ID", "1302"),
        "bad-proof": ("BIOME_RECEIPT", "d" * 64),
        "expired": ("PROOF_TIME", "1"),
        "merge": ("BIOME_REVIEW_STAGE", "merge"),
        "bad-key": ("GEMINI_API_KEY", "invalid"),
        "other-head": ("VERIFIED_HEAD", "e" * 40),
        "wrong-policy": ("BIOME_PROJECT", json.dumps(policy)),
    }
    if change in changes:
        monkeypatch.setenv(*changes[change])
    if change == "replaced-build":
        build["id"] += 1
    result = ns["main"]("critique")
    assert result == int(change != "ok")
    expected = {
        "ok": 2,
        "second-veto": 2,
        "veto": 1,
        "build-after-first": 1,
        "retry-after-second": 2,
    }.get(change, 0)
    assert calls == ["api.openai.com", "generativelanguage.googleapis.com"][:expected]
    assert len(signed) == 11
    text = capsys.readouterr().out
    assert "untrusted" not in text and "octocat" not in text
    assert ("Held." in text) == (change != "ok")

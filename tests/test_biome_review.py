"""Private development patch reports using synthetic CI, build and registry evidence."""

import json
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
def test_private_report(change, api, pilot, gate, proposal, proof, monkeypatch, capsys):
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
    code = ns["main"]()
    report = capsys.readouterr().out
    assert "untrusted" not in report
    if change == "pass":
        assert len(signed) == 11 and code == 0 and "No approval or merge" in report
    else:
        assert code == 1 and "Held" in report
        if change not in {"second-build", "advanced", "malware"}:
            assert not signed

"""Exercise the complete shadow path from synthetic GitHub responses to job outputs."""

import base64
import hashlib
import socket
import sys
from urllib.parse import parse_qs, urlsplit

import pytest
import test_advisory
import test_biome_proof
import test_maintenance

pilot = test_advisory.pilot
api = test_advisory.api
proof = test_biome_proof.proof
proposal = test_biome_proof.proposal
gate = test_maintenance.gate


def _tree(responses, revision, files):
    entries = [{"path": "src", "mode": "040000", "type": "tree", "sha": "c" * 40}]
    for path, raw in files.items():
        sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
        responses[f"/git/blobs/{sha}"] = {
            "sha": sha,
            "size": len(raw),
            "encoding": "base64",
            "content": base64.encodebytes(raw).decode(),
        }
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": sha})
    responses[f"/git/trees/{revision}"] = {"truncated": False, "tree": entries}


@pytest.mark.parametrize(
    "change",
    ["none", "malware", "base-advanced", "unexpected-lock", "wrong-suite", "retry", "bad-main"],
)
def test_shadow_replay(change, gate, api, pilot, proposal, proof, monkeypatch, tmp_path):
    pr, commit, run, checks = api
    before, after, _, version, signed = proposal
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    for ref in ("head", "base"):
        pr[ref]["repo"] = pr[ref]["repo"] | {"id": 1301838732}
    monkeypatch.setenv("GITHUB_REPOSITORY_ID", "1301838732")
    pr["head"]["ref"] = "dependabot/npm_and_yarn/biome-patch-abc1234567"
    pr.update(
        mergeable=True,
        mergeable_state="clean",
        changed_files=2,
        locked=False,
        requested_reviewers=[],
        requested_teams=[],
        labels=[{"name": "dependencies"}, {"name": "javascript"}],
        review_comments=0,
        comments=0,
    )
    commit["files"][0]["patch"] = "\n".join(
        sign
        + next(line for line in files["package.json"].decode().splitlines() if proof.MAIN in line)
        for sign, files in (("-", before), ("+", after))
    )
    if change == "wrong-suite":
        checks[0]["check_suite"]["id"] += 1
    if change == "retry":
        run["run_attempt"] += 1
    if change == "unexpected-lock":
        after["pnpm-lock.yaml"] += b"overrides: {}\n"

    extra = {
        "/pulls/7/reviews?per_page=1": [],
        "/rules/branches/main": [
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [
                        {"context": job["name"], "integration_id": 15368}
                        for job in checks
                        if job["conclusion"] == "success"
                    ],
                },
            }
        ],
    }
    extra.update(test_maintenance.main_responses())
    if change == "bad-main":
        extra[test_maintenance.MAIN_JOBS]["jobs"][0]["conclusion"] = "failure"
    _tree(extra, base, before)
    _tree(extra, head, after)
    synthetic_api = pilot.github

    def github(path):
        if change == "base-advanced" and signed and path == "/git/ref/heads/main":
            return {"object": {"sha": "e" * 40}}
        return extra[path] if path in extra else synthetic_api(path)

    monkeypatch.setitem(gate, "api", pilot)
    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setitem(sys.modules, "biome_proof", proof)
    monkeypatch.setattr(
        socket, "create_connection", lambda *_: pytest.fail("unexpected network call")
    )
    looked_up = []

    def advisory(host, path, token):
        parts = urlsplit(path)
        query = parse_qs(parts.query, strict_parsing=True)
        if (host, parts.path, token) != ("api.github.com", "/advisories", "fixture"):
            pytest.fail("unexpected network call")
        (kind,) = query.pop("type")
        assert query == {
            "ecosystem": ["npm"],
            "per_page": ["1"],
            "affects": [",".join(f"{name}@{version}" for name in proof.NAMES)],
        }
        looked_up.append(kind)
        return [{"type": "malware"}] if change == kind == "malware" else []

    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(pilot, "request", advisory)
    monkeypatch.setitem(gate, "merge", lambda *_: pytest.fail("unexpected publication"))
    output = tmp_path / "job-outputs"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("TRIGGER_ID", str(run["id"]))
    monkeypatch.setenv("STAGE", "shadow")
    if change == "none":
        gate["review"]("7", "prove")
        assert len(signed) == 11
        assert output.read_text().splitlines() == [f"head={head}", "issued=2200"]
    else:
        with pytest.raises(ValueError):
            gate["review"]("7", "prove")
        if change == "base-advanced":
            assert len(signed) == 11
        assert not output.exists()
    if change in {"none", "malware", "base-advanced"}:
        assert looked_up == ["reviewed", "malware"]
    else:
        assert looked_up == []

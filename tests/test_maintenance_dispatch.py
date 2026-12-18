"""Exercise the post-publication jobs with fictional GitHub responses only."""

import subprocess
from pathlib import Path

import pytest
import test_maintenance
import yaml

gate = test_maintenance.gate
ROOT = Path(__file__).parents[1]
MERGED = "c" * 40


@pytest.mark.parametrize(
    "reply", ["21", "0", "", "21\nrun_id=42", "untrusted", "unavailable", "no-sha"]
)
def test_single_fixed_dispatch(tmp_path, reply):
    workflow = yaml.safe_load((ROOT / ".github/workflows/patch-review.yml").read_text())
    (step,) = workflow["jobs"]["dispatch"]["steps"]
    assert step["shell"] == "bash"
    assert "${{" not in step["run"]
    output = tmp_path / "output"
    # Substitute the CLI inside an empty PATH. Even a malformed command cannot contact GitHub.
    fake = """
    gh() {
        echo "$*" >> calls
        if [[ "$REPLY" == unavailable ]]; then
            echo 'untrusted' >&2
            return 1
        fi
        printf '%s\\n' "$REPLY"
    }
    """
    result = subprocess.run(
        ["/bin/bash", "-eo", "pipefail", "-c", fake + step["run"]],
        env={
            "PATH": str(tmp_path),
            "GITHUB_REPOSITORY": "octocat/hello-world",
            "REPLY": reply,
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
            "MERGED_SHA": "" if reply == "no-sha" else MERGED,
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    if reply == "no-sha":
        assert result.returncode != 0 and not (tmp_path / "calls").exists()
        assert not output.exists()
        return
    assert (tmp_path / "calls").read_text().splitlines() == [
        "api --method POST repos/octocat/hello-world/actions/workflows/314057458/dispatches "
        "-H X-GitHub-Api-Version: 2026-03-10 -f ref=main --jq .workflow_run_id"
    ]
    assert "untrusted" not in result.stdout + result.stderr
    if reply == "21":
        assert result.returncode == 0
        assert output.read_text() == "run_id=21\n"
    else:
        assert result.returncode != 0 and not output.exists()
        assert "Do not repeat the merge" in (tmp_path / "summary").read_text()


@pytest.mark.parametrize(
    "case",
    [
        "success",
        "wrong-run",
        "stale",
        "changed-main",
        "queued",
        "skipped",
        "wrong-event",
        "rerun",
        "red",
        "different-latest",
        "timeout",
        "missing-output",
        "same-as-base",
        "wrong-id",
    ],
)
def test_verify_exact_publication(gate, monkeypatch, capsys, case):
    monkeypatch.setenv("MERGED_SHA", MERGED)
    monkeypatch.setenv("CI_RUN_ID", "21")
    state = test_maintenance.main_responses()
    latest = state[test_maintenance.MAIN_RUNS]["workflow_runs"][0]
    latest.update(event="workflow_dispatch", head_sha=MERGED)
    for job in state[test_maintenance.MAIN_JOBS]["jobs"]:
        job["head_sha"] = MERGED
    state["/git/ref/heads/main"] = {"object": {"sha": MERGED}}
    run = state["/actions/runs/21"] = latest.copy()
    match case:
        case "wrong-run":
            run["id"] = 22
        case "stale":
            run["head_sha"] = test_maintenance.BASE
        case "changed-main":
            state["/git/ref/heads/main"]["object"]["sha"] = "f" * 40
        case "queued" | "timeout":
            run.update(status="queued", conclusion=None)
        case "skipped":
            state[test_maintenance.MAIN_JOBS]["jobs"][0]["conclusion"] = "skipped"
        case "wrong-event":
            run["event"] = "push"
        case "rerun":
            run["run_attempt"] = 2
        case "red":
            run["conclusion"] = "failure"
        case "different-latest":
            latest["id"] = 22
        case "missing-output":
            monkeypatch.delenv("CI_RUN_ID")
        case "same-as-base":
            monkeypatch.setenv("MERGED_SHA", test_maintenance.BASE)
        case "wrong-id":
            monkeypatch.setenv("CI_RUN_ID", "21/../../untrusted")

    reads = []

    def read(path):
        reads.append(path)
        return state[path]

    def wait(seconds):
        assert seconds > 0
        if case == "queued":
            run.update(status="completed", conclusion="success")

    monkeypatch.setattr(gate["api"], "github", read)
    monkeypatch.setitem(gate, "sleep", wait)
    monkeypatch.setitem(gate, "merge", lambda *_: pytest.fail("second write"))
    ok = case in {"success", "queued"}
    assert gate["main"]("verify") == int(not ok)
    out, err = capsys.readouterr()
    assert "untrusted" not in out + err
    if ok:
        assert "Verified main CI" in out and MERGED in out
        assert test_maintenance.MAIN_JOBS in reads and reads[-1] == "/git/ref/heads/main"
        assert reads.count("/actions/runs/21") == (2 if case == "queued" else 1)
    else:
        assert "Do not repeat the merge" in out
    if case in {"wrong-id", "missing-output", "same-as-base"}:
        assert not reads
    if case == "timeout":
        assert 1 < len(reads) <= 60

"""Synthetic GitHub evidence. No candidate files are run or model requests sent."""

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE, HEAD = "a" * 40, "b" * 40
REPO = {"id": 1, "full_name": "octocat/hello-world"}


@pytest.fixture
def pilot(monkeypatch):
    spec = importlib.util.spec_from_file_location("advisory", ROOT / "scripts/advisory.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO["full_name"])
    monkeypatch.setenv("GITHUB_REPOSITORY_ID", str(REPO["id"]))
    monkeypatch.setenv("GITHUB_SHA", BASE)
    return module


@pytest.fixture
def api(pilot, monkeypatch):
    pr = {
        "state": "open",
        "draft": False,
        "number": 7,
        "commits": 1,
        "user": {"id": 49699333, "login": "dependabot[bot]", "type": "Bot"},
        "base": {"ref": "main", "sha": BASE, "repo": REPO},
        "head": {"ref": "dependabot/npm_and_yarn/biome", "sha": HEAD, "repo": REPO},
        "title": "untrusted PR prose",
    }
    commit = {
        "sha": HEAD,
        "parents": [{"sha": BASE}],
        "author": {"id": 49699333},
        "committer": {"id": 19864447},
        "commit": {"verification": {"verified": True, "reason": "valid"}},
        "files": [
            {
                "filename": "package.json",
                "status": "modified",
                "changes": 2,
                "patch": "@@ -3,1 +3,1 @@\n"
                '-    "@biomejs/biome": "2.6.8",\n+    "@biomejs/biome": "2.6.9",',
            },
            {
                "filename": "pnpm-lock.yaml",
                "status": "modified",
                "changes": 92,
                "patch": "untrusted lockfile prose",
            },
        ],
    }
    run = {
        "id": 12,
        "event": "pull_request",
        "head_sha": HEAD,
        "run_attempt": 1,
        "workflow_id": 314057458,
        "path": ".github/workflows/ci.yml",
        "status": "completed",
        "conclusion": "success",
        "check_suite_id": 20,
        "pull_requests": [{"number": 7, "head": {"sha": HEAD}, "base": {"sha": BASE}}],
    }
    checks = [
        {
            "app": {"id": 15368},
            "head_sha": HEAD,
            "check_suite": {"id": 20},
            "status": "completed",
            "name": name,
            "conclusion": "skipped" if name == "suggest-repair" else "success",
        }
        for name in [
            "check",
            "dependency-review",
            "Dependency audit",
            "Secret scan",
            "macOS restricted-agent boundary",
            "suggest-repair",
        ]
    ]
    jobs = []
    for index, check in enumerate(checks, 100):
        check["id"] = index
        check["url"] = f"https://api.github.com/repos/octocat/hello-world/check-runs/{index}"
        jobs.append(
            {
                "run_id": run["id"],
                "run_attempt": 1,
                "name": check["name"],
                "head_sha": HEAD,
                "check_run_url": check["url"],
                "status": "completed",
                "conclusion": check["conclusion"],
            }
        )
    responses = {
        "/git/ref/heads/main": {"object": {"sha": BASE}},
        "/pulls/7": pr,
        f"/commits/{HEAD}": commit,
        f"/actions/runs?event=pull_request&head_sha={HEAD}&per_page=2": {
            "total_count": 1,
            "workflow_runs": [run],
        },
        f"/commits/{HEAD}/check-runs?filter=all&per_page=100": {
            "total_count": 6,
            "check_runs": checks,
        },
        "/actions/runs/12/attempts/1/jobs?per_page=10": {
            "total_count": 6,
            "jobs": jobs[::-1],
        },
    }
    monkeypatch.setattr(pilot, "github", responses.__getitem__)
    return pr, commit, run, checks


def test_default_is_unpaid_and_never_implies_approval(pilot, api, monkeypatch):
    monkeypatch.setattr(pilot, "advise", lambda _: pytest.fail("unexpected model call"))
    summary = pilot.review("7", False)
    assert HEAD in summary and BASE in summary and "2.6.9" in summary
    assert "Hold" in summary and "untrusted" not in summary


@pytest.mark.parametrize(
    "change",
    [
        lambda jobs: jobs[0].update(run_id=99),
        lambda jobs: jobs[0].update(run_attempt=2),
        lambda jobs: jobs[0].update(head_sha="c" * 40),
        lambda jobs: jobs[0].update(check_run_url=jobs[1]["check_run_url"]),
        lambda jobs: jobs[0].update(conclusion="failure"),
        lambda jobs: jobs[0].update(status="queued"),
        lambda jobs: jobs[0].update(name="unrelated"),
        lambda jobs: jobs.pop(),
    ],
)
def test_green_suite_must_match_first_attempt_jobs(pilot, api, change, monkeypatch):
    jobs = pilot.github("/actions/runs/12/attempts/1/jobs?per_page=10")["jobs"]
    change(jobs)
    monkeypatch.setattr(pilot, "advise", lambda _: pytest.fail("unexpected model call"))
    with pytest.raises(ValueError):
        pilot.review("7", True)


def test_missing_check_links_do_not_bind_jobs(pilot, api):
    jobs = pilot.github("/actions/runs/12/attempts/1/jobs?per_page=10")["jobs"]
    jobs[-1]["check_run_url"] = api[3][0]["url"] = None
    with pytest.raises(ValueError):
        pilot.ci("7", BASE, HEAD)


@pytest.mark.parametrize(
    "change",
    [
        lambda p, c, r, checks: p["head"].update(repo={"id": 8}),
        lambda p, c, r, checks: p["user"].update(id=123),
        lambda p, c, r, checks: p.update(draft=True),
        lambda p, c, r, checks: p["base"].update(sha="c" * 40),
        lambda p, c, r, checks: c["author"].update(id=123),
        lambda p, c, r, checks: c["commit"]["verification"].update(verified=False),
        lambda p, c, r, checks: c["parents"].append({"sha": "e" * 40}),
        lambda p, c, r, checks: c["files"].append({"filename": "scripts/run.sh"}),
        lambda p, c, r, checks: c["files"][0].update(patch="prose"),
        lambda p, c, r, checks: c["files"][0].update(
            patch=c["files"][0]["patch"].replace("2.6.9", "2.7.0")
        ),
        lambda p, c, r, checks: r.update(workflow_id=101),
        lambda p, c, r, checks: r.update(run_attempt=2),
        lambda p, c, r, checks: checks[0].update(conclusion="neutral"),
        lambda p, c, r, checks: checks[0].update(check_suite={"id": 890}),
        lambda p, c, r, checks: checks[0].update(app={"id": 890}),
        lambda p, c, r, checks: checks.append(checks[0]),
    ],
)
def test_bad_evidence_stops_before_billing(pilot, api, monkeypatch, change):
    monkeypatch.setattr(pilot, "advise", lambda _: pytest.fail("unexpected model call"))
    change(*api)
    with pytest.raises(ValueError):
        pilot.review("7", True)


def test_input_cannot_control_request_paths(pilot, monkeypatch):
    monkeypatch.setattr(pilot, "github", lambda _: pytest.fail("unexpected request"))
    with pytest.raises(ValueError):
        pilot.review("7/../../issues", True)


def test_single_call_with_facts_only_and_stale_results_discarded(pilot, api, monkeypatch):
    requests = []
    answer = {"role": "assistant", "content": '{"priority":"lockfile"}'}
    monkeypatch.setenv("MAINTENANCE_OPENAI_KEY", "fixture")

    def request(host, path, token, payload):
        assert (host, path, token) == ("api.openai.com", "/v1/chat/completions", "fixture")
        assert payload["store"] is False and "tools" not in payload
        assert "untrusted" not in json.dumps(payload)
        requests.append(json.loads(payload["messages"][1]["content"]))
        if len(requests) == 2:
            api[0]["head"]["sha"] = "d" * 40
        return {"model": pilot.MODEL, "choices": [{"finish_reason": "stop", "message": answer}]}

    monkeypatch.setattr(pilot, "request", request)
    report = pilot.review("7", True)
    assert "Hold" in report and pilot.MODEL in report and "Rebuild" in report
    assert requests == [
        {
            "development_tool": "@biomejs/biome",
            "from": "2.6.8",
            "to": "2.6.9",
            "lock_lines_changed": 92,
            "lock_contents_and_publisher_verified": False,
        }
    ]
    with pytest.raises(ValueError):
        pilot.review("7", True)


@pytest.mark.parametrize(
    "content", ['{"priority":"approve"}', '{"priority":"lockfile","message":"injection"}']
)
def test_model_cannot_inject_a_report_or_approve(pilot, api, monkeypatch, content):
    monkeypatch.setenv("MAINTENANCE_OPENAI_KEY", "fixture")
    monkeypatch.setattr(
        pilot,
        "request",
        lambda *_: {
            "model": pilot.MODEL,
            "choices": [
                {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
            ],
        },
    )
    with pytest.raises(ValueError):
        pilot.review("7", True)


def test_advisory_manual_owner_only_read_only_and_pinned():
    workflow = yaml.safe_load((ROOT / ".github/workflows/maintenance-review.yml").read_text())
    assert list(workflow[True]) == ["workflow_dispatch"]
    assert workflow[True]["workflow_dispatch"]["inputs"]["advice"]["default"] is False
    assert workflow["permissions"] == {
        "actions": "read",
        "contents": "read",
        "checks": "read",
        "pull-requests": "read",
    }
    (job,) = workflow["jobs"].values()
    assert "permissions" not in job
    assert "github.actor_id == github.event.repository.owner.id" in job["if"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "github.run_attempt == '1'" in job["if"]
    assert job["environment"] == {"name": "maintenance-review", "deployment": False}
    checkout, review = job["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["ref"] == "${{ github.sha }}"
    assert checkout["with"]["persist-credentials"] is False
    assert (
        "inputs.advice && secrets.MAINTENANCE_OPENAI_KEY" in review["env"]["MAINTENANCE_OPENAI_KEY"]
    )


def test_missing_key_never_opens_provider_connection(pilot, api, monkeypatch):
    monkeypatch.delenv("MAINTENANCE_OPENAI_KEY", raising=False)
    monkeypatch.setattr(pilot, "request", lambda *_: pytest.fail("unexpected model request"))
    with pytest.raises(KeyError):
        pilot.review("7", True)


def test_main_advance_prevents_inference(pilot, api, monkeypatch):
    original = pilot.github
    replies = iter([BASE, "c" * 40])

    def github(path):
        if path == "/git/ref/heads/main":
            return {"object": {"sha": next(replies)}}
        return original(path)

    monkeypatch.setattr(pilot, "github", github)
    monkeypatch.setattr(pilot, "advise", lambda _: pytest.fail("unexpected model call"))
    with pytest.raises(ValueError):
        pilot.review("7", True)

"""No live PRs, runner credentials, registries, or model calls."""

import json
import runpy
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

ROOT = Path(__file__).parents[1]
BASE, HEAD = "a" * 40, "b" * 40
MAIN_RUNS = "/actions/workflows/ci.yml/runs?branch=main&per_page=1&exclude_pull_requests=true"
MAIN_JOBS = "/actions/runs/21/attempts/1/jobs?per_page=10"


@pytest.fixture
def gate(monkeypatch):
    ns = runpy.run_path(str(ROOT / "scripts/maintenance.py"))
    for key, value in {
        "GITHUB_SHA": BASE,
        "GITHUB_REPOSITORY_ID": "1301838732",
        "GITHUB_REPOSITORY": "octocat/hello-world",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_run",
        "TRIGGER_ID": "27",
        "PR_NUMBER": "7",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PROOF_TIME", "2000")
    monkeypatch.setitem(ns["evidence"].__globals__, "time", lambda: 2200)
    return ns["evidence"].__globals__


def main_responses():
    run = {
        "id": 21,
        "event": "push",
        "head_branch": "main",
        "head_sha": BASE,
        "repository": {"id": 1301838732},
        "head_repository": {"id": 1301838732},
        "workflow_id": 314057458,
        "path": ".github/workflows/ci.yml",
        "status": "completed",
        "conclusion": "success",
        "run_attempt": 1,
    }
    jobs = [
        {
            "id": index,
            "run_id": 21,
            "run_attempt": 1,
            "head_sha": BASE,
            "status": "completed",
            "name": name,
            "conclusion": "skipped"
            if name in {"dependency-review", "suggest-repair"}
            else "success",
        }
        for index, name in enumerate(
            (
                "check",
                "dependency-review",
                "Dependency audit",
                "Secret scan",
                "macOS restricted-agent boundary",
                "suggest-repair",
            ),
            100,
        )
    ]
    return {
        MAIN_RUNS: {"workflow_runs": [run]},
        MAIN_JOBS: {"total_count": len(jobs), "jobs": jobs},
    }


@pytest.fixture
def state(gate, monkeypatch):
    import biome_proof

    monkeypatch.setattr(biome_proof, "_registry", lambda *args: {})
    api = gate["api"]
    expected = {n for n, v in api.CHECKS.items() if v == "success"}
    rules = [
        {
            "type": "required_status_checks",
            "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [
                    {"context": n, "integration_id": 15368} for n in expected
                ],
            },
        }
    ]
    pr = {
        "head": {"sha": HEAD, "ref": "dependabot/npm_and_yarn/biome-patch-abc1234567"},
        "base": {"sha": BASE},
        "mergeable": True,
        "mergeable_state": "clean",
        "changed_files": 2,
        "locked": False,
        "requested_reviewers": [],
        "requested_teams": [],
        "labels": [],
        "comments": 0,
        "review_comments": 0,
    }
    responses = {"/rules/branches/main": rules, "/pulls/7": pr, "/pulls/7/reviews?per_page=1": []}
    responses.update(main_responses())
    monkeypatch.setattr(api, "revision", lambda n: (BASE, HEAD))
    monkeypatch.setattr(api, "ci", lambda *args: 27)
    monkeypatch.setattr(api, "github", responses.__getitem__)
    monkeypatch.setattr(
        api,
        "patch",
        lambda *args: {"from": "2.6.8", "to": "2.6.9", "development_tool": "@biomejs/biome"},
    )
    return responses


def test_exact_evidence(gate, state):
    assert gate["evidence"]("7") == (BASE, HEAD, 27)


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "schedule"])
def test_main_holds_even_a_complete_green_retry(gate, state, event):
    state[MAIN_RUNS]["workflow_runs"][0].update(event=event, run_attempt=2)
    latest = state[MAIN_JOBS.replace("/1/", "/2/")] = state.pop(MAIN_JOBS)
    for job in latest["jobs"]:
        job["run_attempt"] = 2
    latest["jobs"].reverse()
    with pytest.raises(ValueError, match="main CI"):
        gate["evidence"]("7")


@pytest.mark.parametrize(
    ("target", "change"),
    [
        ("run", {"status": "in_progress"}),
        ("run", {"conclusion": "failure"}),
        ("run", {"event": "pull_request"}),
        ("run", {"head_branch": "other"}),
        ("run", {"head_sha": HEAD}),
        ("run", {"head_repository": {"id": 42}}),
        ("run", {"repository": {"id": 42}}),
        ("run", {"workflow_id": 42}),
        ("run", {"path": "untrusted"}),
        ("run", {"run_attempt": True}),
        ("job", {"status": "queued"}),
        ("job", {"conclusion": "skipped"}),
        ("job", {"run_id": 22}),
        ("job", {"id": 101}),
        ("job", {"head_sha": HEAD}),
        ("job", {"name": "untrusted"}),
        ("job", {"run_attempt": 2}),
        ("page", {"total_count": 7}),
        ("page", {"jobs": []}),
        ("list", {"workflow_runs": []}),
    ],
)
def test_incomplete_main_blocks_paid_work(gate, state, monkeypatch, capsys, target, change):
    monkeypatch.setattr(
        gate["api"],
        "patch",
        lambda *_: {
            "development_tool": "@biomejs/biome",
            "from": "2.6.8",
            "to": "2.6.9",
            "lock_lines_changed": 20,
        },
    )
    targets = {
        "run": state[MAIN_RUNS]["workflow_runs"][0],
        "job": state[MAIN_JOBS]["jobs"][0],
        "page": state[MAIN_JOBS],
        "list": state[MAIN_RUNS],
    }
    targets[target].update(change)
    monkeypatch.setenv("STAGE", "review")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setitem(gate, "reviewer_config", lambda *_: pytest.fail("reviewer reached"))
    assert gate["main"]("critique") == 1
    out, err = capsys.readouterr()
    assert "main CI" in out and "untrusted" not in out + err


def test_main_goes_red_before_squash(gate, state, monkeypatch):
    import biome_proof

    monkeypatch.setattr(biome_proof, "has_npm_advisories", lambda _: False)
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setitem(gate, "merge", lambda *_: pytest.fail("unhealthy main"))

    def changed(*args, **kwargs):
        state[MAIN_JOBS]["jobs"][0]["conclusion"] = "failure"

    monkeypatch.setitem(gate, "check_advisories", changed)
    with pytest.raises(ValueError, match="main CI"):
        gate["publish"]("7")


@pytest.mark.parametrize("branch", ["node-tooling-123", "biome-patch-", "biome-patch-a/foo"])
def test_other_groups_never_qualify_even_if_trigger_changes(gate, state, branch):
    state["/pulls/7"]["head"]["ref"] = "dependabot/npm_and_yarn/" + branch
    with pytest.raises(ValueError, match="proposal"):
        gate["evidence"]("7")


@pytest.mark.parametrize(
    ("stage", "operation"),
    [("revision", "revision"), ("checks", "ci"), ("manifest", "patch")],
)
def test_shadow_summary_identifies_holds_without_untrusted_output(
    gate, state, stage, operation, monkeypatch, capsys
):
    def invalid(*args):
        raise ValueError("Untrusted PR text")

    monkeypatch.setattr(gate["api"], operation, invalid)
    assert gate["main"]("prove") == 1
    out, err = capsys.readouterr()
    assert "Held" in out and stage in out
    assert "Untrusted" not in out + err


@pytest.mark.parametrize(
    "failure",
    [
        "rules",
        "strict",
        "app",
        "missing",
        "dissent",
        "changes",
        "label",
        "head",
        "trigger",
        "retry",
        "pr",
        "method",
    ],
)
def test_hold(gate, state, failure, monkeypatch):
    params = state["/rules/branches/main"][0]["parameters"]
    pr = state["/pulls/7"]
    match failure:
        case "rules":
            state["/rules/branches/main"].clear()
        case "strict":
            params["strict_required_status_checks_policy"] = False
        case "app":
            params["required_status_checks"][0]["integration_id"] = 0
        case "missing":
            params["required_status_checks"].pop()
        case "dissent":
            state["/pulls/7/reviews?per_page=1"].append({"state": "CHANGES_REQUESTED"})
        case "changes":
            pr["changed_files"] = 3
        case "label":
            pr["labels"] = [{"name": "hold"}]
        case "head":
            pr["head"]["sha"] = "c" * 40
        case "trigger":
            monkeypatch.setenv("TRIGGER_ID", "123")
        case "retry":
            monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
        case "pr":
            monkeypatch.setenv("GITHUB_REF", "refs/heads/other")
        case "method":
            monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
    with pytest.raises(ValueError):
        gate["evidence"]("7")


def test_no_changed_tree_except_two_regular_blobs(gate, monkeypatch):
    tree = [
        {"path": k, "type": "blob", "mode": "100644", "sha": str(i) * 40}
        for i, k in enumerate(["package.json", "pnpm-lock.yaml", "other"])
    ]
    data = {
        f"/git/trees/{BASE}": {"truncated": False, "tree": tree},
        f"/git/trees/{HEAD}": {
            "truncated": False,
            "tree": [tree[0] | {"sha": "a" * 40}, tree[1] | {"sha": "b" * 40}, tree[2].copy()],
        },
    }
    monkeypatch.setattr(gate["api"], "github", data.__getitem__)
    monkeypatch.setitem(gate, "blob", lambda sha: sha.encode())
    before, after = gate["source_pair"](BASE, HEAD)
    assert before.keys() == after.keys() == {"package.json", "pnpm-lock.yaml"}
    for i in range(3):
        changed = data[f"/git/trees/{HEAD}"]["tree"][i]
        changed["mode"] = "120000"
        with pytest.raises(ValueError):
            gate["source_pair"](BASE, HEAD)
        changed["mode"] = "100644"
    data[f"/git/trees/{HEAD}"]["truncated"] = True
    with pytest.raises(ValueError):
        gate["source_pair"](BASE, HEAD)


def test_exact_merge_only_when_unchanged(gate, state, monkeypatch):
    calls = []
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(gate["api"], "request", lambda *args: [])
    monkeypatch.setitem(gate, "merge", lambda n, h: calls.append((n, h)))
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    gate["publish"]("7")
    assert calls == [("7", HEAD)]
    monkeypatch.setenv("VERIFIED_HEAD", "0" * 40)
    with pytest.raises(ValueError):
        gate["publish"]("7")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("STAGE", "shadow")
    with pytest.raises(ValueError):
        gate["publish"]("7")
    assert len(calls) == 1


REVIEW_KEYS = {"openai": "sk-" + "fixture-" * 3, "gemini": "AQ." + "fixture-" * 3}


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("GEMINI_MODEL", ""),
        ("GEMINI_MODEL", "unexpected/path"),
        ("OPENAI_MODEL", REVIEW_KEYS["gemini"]),
        ("GEMINI_API_KEY", ""),
        ("GEMINI_API_KEY", REVIEW_KEYS["openai"]),
        ("OPENAI_API_KEY", REVIEW_KEYS["gemini"]),
        ("GEMINI_API_KEY", REVIEW_KEYS["gemini"] + "\n"),
        ("OPENAI_API_KEY", "sk-short"),
    ],
)
def test_misconfigured_pair_never_contacts_either_provider(
    gate, state, monkeypatch, capsys, setting, value
):
    monkeypatch.setenv("STAGE", "review")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    for provider, key in REVIEW_KEYS.items():
        monkeypatch.setenv(provider.upper() + "_MODEL", provider + "-demo")
        monkeypatch.setenv(provider.upper() + "_API_KEY", key)
    monkeypatch.setenv(setting, value)
    patch = gate["api"].patch(BASE, HEAD)
    monkeypatch.setattr(gate["api"], "patch", lambda *args: dict(patch, lock_lines_changed=95))
    monkeypatch.setattr(gate["api"], "request", lambda *args: pytest.fail("provider contacted"))
    assert gate["main"]("critique") == 1
    out, err = capsys.readouterr()
    assert "reviewer configuration" in out
    assert "fixture" not in out + err


@pytest.mark.parametrize(
    "usage",
    [
        None,
        [],
        {"prompt_tokens": 80},
        {"prompt_tokens": True, "completion_tokens": 2, "total_tokens": 3},
        {"prompt_tokens": 80, "completion_tokens": -1, "total_tokens": 79},
        {"prompt_tokens": 80, "completion_tokens": 12, "total_tokens": 93},
        {"prompt_tokens": 80, "completion_tokens": "untrusted", "total_tokens": 92},
        {"prompt_tokens": 10**10, "completion_tokens": 12, "total_tokens": 10**10 + 12},
    ],
)
def test_invalid_usage_is_unavailable_and_never_changes_a_review(gate, monkeypatch, capsys, usage):
    monkeypatch.setenv("OPENAI_MODEL", "demo")
    monkeypatch.setenv("OPENAI_API_KEY", REVIEW_KEYS["openai"])
    message = {"role": "assistant", "content": '{"risk":"clear"}'}
    response = {
        "model": "demo",
        "usage": usage,
        "choices": [{"finish_reason": "stop", "message": message}],
    }
    monkeypatch.setattr(gate["api"], "request", lambda *args: response)
    gate["critique"]("openai", {"to": "1.2.3"})
    out = capsys.readouterr().out
    assert "token counts unavailable" in out and "no additional concern" in out
    assert "untrusted" not in out and "fixture" not in out


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_review_explicitly_requests_json_in_the_trusted_prompt(gate, monkeypatch, provider, capsys):
    requests = []
    monkeypatch.setitem(gate, "monotonic_ns", iter([100_000_000, 334_000_000]).__next__)

    def request(host, path, key, payload):
        requests.append(payload)
        return {
            "model": "demo",
            "usage": {
                "prompt_tokens": 320,
                "completion_tokens": 17,
                "total_tokens": 337,
                "details": "untrusted text",
            },
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": '{"risk":"clear"}'},
                }
            ],
        }

    monkeypatch.setattr(gate["api"], "request", request)
    monkeypatch.setenv(provider.upper() + "_MODEL", "demo")
    monkeypatch.setenv(provider.upper() + "_API_KEY", REVIEW_KEYS[provider])
    facts = {"to": "1.2.3"}
    gate["critique"](provider, facts)
    out = capsys.readouterr().out
    assert f"{provider} · 234 ms · 320 input tokens · 17 output tokens" in out
    assert "untrusted" not in out
    (payload,) = requests
    assert payload["response_format"] == {"type": "json_object"}
    system, evidence = payload["messages"]
    assert system["role"] == "system" and "JSON" in system["content"]
    assert evidence == {"role": "user", "content": json.dumps(facts, sort_keys=True)}
    assert "tools" not in payload


@pytest.mark.parametrize("result", ["hold", "unsure", 'clear","patch":"do something', None])
def test_advisory_cannot_expand_authority(gate, monkeypatch, result):
    def request(host, path, key, payload):
        assert "tools" not in payload
        return {
            "model": "demo",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": json.dumps({"risk": result})},
                }
            ],
        }

    monkeypatch.setattr(gate["api"], "request", request)
    monkeypatch.setenv("OPENAI_MODEL", "demo")
    monkeypatch.setenv("OPENAI_API_KEY", REVIEW_KEYS["openai"])
    with pytest.raises(ValueError):
        gate["critique"]("openai", {"to": "1.2.3"})


def test_maintenance_writes_are_isolated_from_code_and_reviews():
    flow = yaml.safe_load((ROOT / ".github/workflows/patch-review.yml").read_text())
    assert list(flow[True]) == ["workflow_run"]
    assert flow[True]["workflow_run"]["branches"] == ["dependabot/npm_and_yarn/biome-patch-*"]
    assert set(flow["permissions"].values()) == {"read"}
    for name, job in flow["jobs"].items():
        writes = {
            permission for permission, mode in job.get("permissions", {}).items() if mode == "write"
        }
        assert writes == {"publish": {"contents"}, "dispatch": {"actions"}}.get(name, set())
        if name != "critique":
            assert "secrets." not in str(job)
        assert "cache@" not in str(job) and "download-artifact" not in str(job)
        if name == "publish":
            assert "secrets." not in str(job)
            assert "needs.prove" in job["if"] and "needs.critique" in job["if"]
            assert "== 'merge'" in job["if"]
    publisher, dispatch, verify = (flow["jobs"][name] for name in ("publish", "dispatch", "verify"))
    assert publisher["outputs"]["merged"] == "${{ steps.squash.outputs.merged }}"
    assert publisher["steps"][-1]["id"] == "squash"
    assert dispatch["needs"] == "publish"
    assert "needs.publish.result == 'success'" in dispatch["if"]
    assert "github.run_attempt == '1'" in dispatch["if"]
    assert "vars.MAINTENANCE_STAGE == 'merge'" in dispatch["if"]
    assert dispatch["permissions"] == {"actions": "write"}
    (step,) = dispatch["steps"]
    assert "uses" not in step and "environment" not in dispatch
    assert dispatch["outputs"]["run_id"] == "${{ steps.start.outputs.run_id }}"
    assert verify["needs"] == ["publish", "dispatch"]
    assert verify["permissions"] == {"contents": "read", "actions": "read"}
    assert verify["steps"][0] == publisher["steps"][0]
    assert verify["steps"][-1]["env"]["MERGED_SHA"] == "${{ needs.publish.outputs.merged }}"
    assert verify["steps"][-1]["env"]["CI_RUN_ID"] == "${{ needs.dispatch.outputs.run_id }}"


def test_rebase_commands_are_only_admitted_discussion(gate, state):
    state["/pulls/7"]["comments"] = 2
    command = {"user": {"id": 5209147}, "body": "@dependabot rebase"}
    path = "/issues/7/comments?per_page=10"
    state[path] = [command, command]
    assert gate["evidence"]("7") == (BASE, HEAD, 27)
    for extra in ([], [command | {"user": {"id": 123}}], [command | {"body": "stop"}]):
        state[path] = [command, *extra]
        with pytest.raises(ValueError):
            gate["evidence"]("7")


@pytest.mark.parametrize(
    ("first", "second", "reason"),
    [
        ("clear", "clear", ""),
        ("hold", None, "openai requested a hold"),
        ("clear", "hold", "gemini requested a hold"),
        ("timeout", None, "openai review unavailable or invalid"),
        ("clear", "wrong-model", "gemini review unavailable or invalid"),
        ("clear", "duplicate", "gemini review unavailable or invalid"),
        ("clear", "space", "gemini review unavailable or invalid"),
        ("clear", "extra", "gemini review unavailable or invalid"),
        ("clear", "expire", "proof expiry"),
    ],
)
def test_independent_reviews(gate, state, monkeypatch, capsys, first, second, reason):
    monkeypatch.setenv("STAGE", "review")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setitem(gate, "merge", lambda *args: pytest.fail("review cannot write"))
    for provider in ("OPENAI", "GEMINI"):
        monkeypatch.setenv(provider + "_MODEL", provider + "-demo")
        monkeypatch.setenv(provider + "_API_KEY", REVIEW_KEYS[provider.lower()])
    patch = gate["api"].patch(BASE, HEAD)
    patch.update(lock_lines_changed=95, body="untrusted proposal")
    monkeypatch.setattr(gate["api"], "patch", lambda *args: patch)
    calls = []

    class Connection:
        status = 200

        def __init__(self, host, timeout):
            self.host = host

        def request(self, method, path, body, headers):
            calls.append((self.host, method, path, headers["Authorization"], json.loads(body)))

        def getresponse(self):
            return self

        def read(self, limit):
            result = (first, second)[len(calls) - 1]
            if result == "timeout":
                raise TimeoutError("untrusted failure")
            if result == "expire":
                monkeypatch.setitem(gate, "time", lambda: 3801)
            content = {
                "hold": '{"risk":"hold"}',
                "space": '\u00a0{"risk":"clear"}',
                "extra": '{"risk":"clear","note":"untrusted output"}',
            }.get(result, '{"risk":"clear"}')
            model = calls[-1][-1]["model"] if result != "wrong-model" else "untrusted"
            message = {"role": "assistant", "content": content}
            choice = {"finish_reason": "stop", "message": message}
            raw = json.dumps({"model": model, "choices": [choice]})
            if result == "duplicate":
                raw = raw.replace('"content":', r'"content":"{\"risk\":\"hold\"}","content":')
            return raw.encode()

        def close(self):
            pass

    monkeypatch.setattr(gate["api"].http.client, "HTTPSConnection", Connection)
    assert gate["main"]("critique") == int(bool(reason))
    out, err = capsys.readouterr()
    assert reason in out and ("Held." in out) == bool(reason)
    assert "untrusted" not in out + err and "fixture" not in out + err
    expected = ("openai", "gemini") if second else ("openai",)
    assert out.count("token counts unavailable") == len(expected)
    for provider, (host, method, path, auth, payload) in zip(expected, calls, strict=True):
        assert (host, path) == gate["PROVIDERS"][provider][:2]
        assert method == "POST" and auth == "Bearer " + REVIEW_KEYS[provider]
        assert "untrusted" not in str(payload) and "fixture" not in str(payload)
        system, evidence = payload["messages"]
        assert gate["PROVIDERS"][provider][2] in system["content"]
        assert evidence == calls[0][-1]["messages"][1]
        assert set(json.loads(evidence["content"])) == {
            "development_tool",
            "from",
            "to",
            "lock_lines_changed",
            "verified_artifacts",
            "minimum_release_age_days",
            "known_advisories",
            "checks_passed",
            "exact_reconstruction",
            "verified_publisher",
        }


def test_wrong_blob_or_too_many_fields(gate, monkeypatch):
    import base64
    import hashlib

    raw = b"sample"
    sha = hashlib.sha1(b"blob 6\0sample", usedforsecurity=False).hexdigest()
    data = {"sha": sha, "encoding": "base64", "size": 6, "content": base64.b64encode(raw).decode()}
    monkeypatch.setattr(gate["api"], "github", lambda _: data)
    assert gate["blob"](sha) == raw
    data["content"] = base64.b64encode(b"forged").decode()
    with pytest.raises(ValueError):
        gate["blob"](sha)


@pytest.mark.parametrize("issued", ["", "0", "900", "2801", "not-time", "12.00"])
def test_expired_or_invalid_package_proof_cannot_reach_publish(gate, state, monkeypatch, issued):
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("PROOF_TIME", issued)
    monkeypatch.setitem(gate, "time", lambda: 2800)
    monkeypatch.setitem(gate, "merge", lambda *args: pytest.fail("expired"))
    with pytest.raises(ValueError):
        gate["publish"]("7")


@pytest.mark.parametrize(("path", "label"), [("patch-review", "Biome"), ("ruff-review", "Ruff")])
def test_report_identifies_the_exact_trigger_without_proposal_text(path, label):
    workflow = Path(__file__).parents[1] / ".github/workflows" / f"{path}.yml"
    flow = yaml.safe_load(workflow.read_text())
    assert flow["run-name"] == label + " evidence for CI ${{ github.event.workflow_run.id }}"


@pytest.mark.parametrize("phase", ["prove", "publish"])
@pytest.mark.parametrize("problem", ["reviewed", "malware", "unavailable", "shape", "clean"])
def test_github_advisory_lookup_covers_binaries_and_stops_publication(
    gate, state, phase, problem, monkeypatch, tmp_path, capsys
):
    import biome_proof

    output = tmp_path / "result"
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setitem(gate, "source_pair", lambda *args: ({}, {}))
    monkeypatch.setattr(
        biome_proof,
        "verify",
        lambda *_args: {
            "to": "2.6.9",
            "lock_contents_and_publisher_verified": True,
            "artifact_count": 11,
            "age_days_minimum": 14,
            "advisory_count": 0,
        },
    )
    merged, requests = [], []
    monkeypatch.setitem(gate, "merge", lambda *args: merged.append(args))

    def request(host, path, token):
        parts = urlsplit(path)
        assert host == "api.github.com" and parts.path == "/advisories" and token == "fixture"
        query = parse_qs(parts.query, strict_parsing=True)
        (kind,) = query.pop("type")
        assert query == {
            "ecosystem": ["npm"],
            "per_page": ["1"],
            "affects": [",".join(name + "@2.6.9" for name in biome_proof.NAMES)],
        }
        requests.append(kind)
        if kind == problem:
            return [{"summary": "untrusted message"}]
        if problem == "unavailable":
            raise OSError("untrusted message")
        return {} if problem == "shape" else []

    monkeypatch.setattr(gate["api"], "request", request)
    result = gate["main"](phase)
    assert requests == (
        ["reviewed"] if problem in ("reviewed", "shape", "unavailable") else ["reviewed", "malware"]
    )
    assert result == int(problem != "clean")
    assert merged == ([("7", HEAD)] if phase == "publish" and problem == "clean" else [])
    assert output.exists() == (phase == "prove" and problem == "clean")
    out, err = capsys.readouterr()
    assert "untrusted" not in out + err
    if problem != "clean":
        assert "Held" in out and "GitHub" in out


@pytest.mark.parametrize("problem", ["advisory", "shape", "timeout", "expired", "changed", "clean"])
def test_publish_rechecks_npm_before_final_evidence(gate, state, monkeypatch, capsys, problem):
    import biome_proof

    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(gate["api"], "request", lambda *args: [])
    events = []
    monkeypatch.setitem(gate, "merge", lambda *args: events.append(args))

    def registry(path, payload):
        assert path == "/-/npm/v1/security/advisories/bulk"
        assert payload == {name: ["2.6.9"] for name in biome_proof.NAMES}
        events.append("npm")
        if problem == "advisory":
            return {biome_proof.NAMES[-1]: [{"title": "untrusted content"}]}
        if problem == "shape":
            return []
        if problem == "timeout":
            raise TimeoutError("untrusted content")
        if problem == "expired":
            monkeypatch.setitem(gate, "time", lambda: 3801)
        if problem == "changed":
            state["/pulls/7"]["head"]["sha"] = "e" * 40
        return {}

    monkeypatch.setattr(biome_proof, "_registry", registry)
    assert gate["main"]("publish") == int(problem != "clean")
    assert events == (["npm", ("7", HEAD)] if problem == "clean" else ["npm"])
    out, err = capsys.readouterr()
    assert "untrusted" not in out + err
    if problem in ("advisory", "shape", "timeout"):
        assert "Held" in out and "npm" in out


def test_review_cannot_merge_after_evidence_expires_during_lookup(gate, state, monkeypatch):
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setitem(gate, "merge", lambda *_: pytest.fail("expired evidence"))

    def delayed(*args):
        monkeypatch.setitem(gate, "time", lambda: 3801)
        return []

    monkeypatch.setattr(gate["api"], "request", delayed)
    with pytest.raises(ValueError):
        gate["publish"]("7")


def test_new_head_during_advisory_lookup_blocks_publish(gate, state, monkeypatch):
    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setitem(gate, "merge", lambda *_: pytest.fail("changed head"))

    def changed(*args):
        state["/pulls/7"]["head"]["sha"] = "e" * 40
        return []

    monkeypatch.setattr(gate["api"], "request", changed)
    with pytest.raises(ValueError, match="proposal"):
        gate["publish"]("7")


@pytest.mark.parametrize("tool", ["biome", "ruff"])
@pytest.mark.parametrize("version", ["2.6.9&affects=other", "2.6", "2.6.9-rc", "v2.6.9"])
def test_advisory_queries_accept_only_normalized_release_numbers(gate, monkeypatch, version, tool):
    monkeypatch.setattr(gate["api"], "request", lambda *_: pytest.fail("unsafe lookup"))
    with pytest.raises(ValueError):
        gate["check_advisories"](version, tool=tool)


@pytest.mark.parametrize(
    "case",
    [
        "clean",
        "lost",
        "lost-open",
        "duplicate",
        "oversized",
        "denied",
        "wrong-receipt",
        "invalid-sha",
        "invalid-tree",
        "rejected",
        "wrong-pr",
        "wrong-head",
        "wrong-target",
        "different-tree",
        "wrong-commit",
        "missing-commit",
        "extra-parent",
        "changed-base",
        "advanced-main",
    ],
)
def test_publisher_verifies_what_landed_without_repeating_write(
    gate, state, monkeypatch, capsys, case, tmp_path
):
    from unittest.mock import Mock

    monkeypatch.setenv("STAGE", "merge")
    monkeypatch.setenv("VERIFIED_HEAD", HEAD)
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setattr(gate["api"], "request", lambda *args: [])
    merged = "c" * 40
    tree = "d" * 40
    output = tmp_path / "publication"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    for sha in (HEAD, merged):
        state[f"/git/commits/{sha}"] = {
            "sha": sha,
            "tree": {"sha": tree},
            "parents": [{"sha": BASE}],
        }
    landed = state[f"/git/commits/{merged}"]
    if case == "invalid-tree":
        for sha in (HEAD, merged):
            state[f"/git/commits/{sha}"]["tree"]["sha"] = "untrusted"
    if case == "different-tree":
        landed["tree"]["sha"] = "e" * 40
    if case == "wrong-commit":
        landed["sha"] = HEAD
    if case == "missing-commit":
        del state[f"/git/commits/{merged}"]
    if case == "extra-parent":
        landed["parents"].append({"sha": HEAD})
    if case == "changed-base":
        landed["parents"][0]["sha"] = "f" * 40

    def respond():
        if case != "lost-open":
            state["/pulls/7"] = {
                "state": "closed",
                "merged": True,
                "number": 8 if case == "wrong-pr" else 7,
                "merge_commit_sha": "untrusted" if case == "invalid-sha" else merged,
                "head": {"sha": BASE if case == "wrong-head" else HEAD},
                "base": {"ref": "other" if case == "wrong-target" else "main"},
            }
            state["/git/ref/heads/main"] = {
                "object": {"sha": HEAD if case == "advanced-main" else merged}
            }
        if case in {"lost", "lost-open"}:
            raise TimeoutError("untrusted detail")
        receipt = {"merged": case != "denied", "sha": HEAD if case == "wrong-receipt" else merged}
        raw = json.dumps(receipt).encode()
        if case == "duplicate":
            raw = b'{"merged":false,' + raw[1:]
        if case == "oversized":
            raw += b" " * 16384
        response = Mock(status=405 if case == "rejected" else 200)
        response.read.side_effect = lambda limit: raw[:limit]
        return response

    conn = Mock()
    conn.getresponse.side_effect = respond
    monkeypatch.setattr(gate["http"].client, "HTTPSConnection", Mock(return_value=conn))
    verified = case in {"clean", "lost"}
    assert gate["main"]("publish") == int(not verified)
    conn.request.assert_called_once()
    assert conn.request.call_args.args == ("PUT", "/repos/octocat/hello-world/pulls/7/merge")
    assert json.loads(conn.request.call_args.kwargs["body"]) == {
        "sha": HEAD,
        "merge_method": "squash",
    }
    out, err = capsys.readouterr()
    assert "Held" not in out and "untrusted" not in out + err
    if verified:
        assert output.read_text() == f"merged={merged}\n"
        assert "Verified" in out and HEAD in out and merged in out
    else:
        assert not output.exists()
        assert "Publication unconfirmed" in out and "Do not retry" in out

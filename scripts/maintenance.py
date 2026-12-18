"""Automated review of one exact Workbench development-tool patch after CI."""

import base64
import hashlib
import http.client
import json
import os
import re
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from time import monotonic_ns, sleep, time
from urllib.parse import urlencode

# Only import adjacent files from the trusted main checkout, even under -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import advisory as api

require = api.require
RUBRIC = "biome-release-v1"
FILES = {"package.json", "pnpm-lock.yaml"}
PROVIDERS = {
    "openai": ("api.openai.com", "/v1/chat/completions", "platform and regression risk"),
    "gemini": (
        "generativelanguage.googleapis.com",
        "/v1beta/openai/chat/completions",
        "supply chain and provenance gaps",
    ),
}


class HoldError(ValueError):
    """Only a fixed, locally defined reason may reach a public job summary."""


@contextmanager
def checking(reason):
    try:
        yield
    except HoldError:
        raise
    except Exception:
        raise HoldError(reason) from None


def evidence(number):
    env = os.environ
    require(
        re.fullmatch("[1-9][0-9]{0,8}", number)
        and env["GITHUB_REPOSITORY_ID"] == "1301838732"
        and env["GITHUB_EVENT_NAME"] == "workflow_run"
        and env["GITHUB_RUN_ATTEMPT"] == "1"
        and env["GITHUB_REF"] == "refs/heads/main"
    )
    with checking("Check the proposal revision and whether main has advanced."):
        base, head = api.revision(number)
        require(base == env["GITHUB_SHA"])
    with checking("Verify the bot signature, parent and single-patch manifest change."):
        api.patch(base, head)
    with checking("Check the first CI run and required checks for this revision."):
        run = api.ci(number, base, head)
        require(str(run) == env["TRIGGER_ID"])
    with checking("Verify strict branch protection and required check sources."):
        branch_rules()
    with checking("Check proposal group, mergeability, labels and outstanding discussion."):
        proposal(number, base, head)
    with checking("Verify the latest main CI run and all required jobs on the current base."):
        main_ci(base)
    return base, head, run


def main_ci(base, *, dispatch=None):
    # Never filter by success or search backwards for a passing run.
    runs = api.github(
        "/actions/workflows/ci.yml/runs?branch=main&per_page=1&exclude_pull_requests=true"
    )
    (run,) = runs["workflow_runs"]
    ident, attempt = run["id"], run["run_attempt"]
    if dispatch is not None:
        require(ident == dispatch and attempt == 1 and run["event"] == "workflow_dispatch")
    require(
        type(ident) is int
        and ident > 0
        and type(attempt) is int
        and attempt > 0
        and run["repository"]["id"] == run["head_repository"]["id"] == 1301838732
        and run["workflow_id"] == 314057458
        and run["path"] == ".github/workflows/ci.yml"
        and run["event"] in {"push", "schedule", "workflow_dispatch"}
        and run["head_branch"] == "main"
        and run["head_sha"] == base
        and run["status"] == "completed"
        and run["conclusion"] == "success"
    )
    # Both PR-only jobs are skipped on main. A partial retry cannot borrow jobs
    # from a prior attempt, even if the overall run is marked successful.
    expected = {**api.CHECKS, "dependency-review": "skipped"}
    page = api.github(f"/actions/runs/{ident}/attempts/{attempt}/jobs?per_page=10")
    jobs = page["jobs"]
    require(
        page["total_count"] == len(jobs) == len(expected)
        and {j["name"]: j["conclusion"] for j in jobs} == expected
        and len({j["id"] for j in jobs}) == len(expected)
        and all(
            type(j["id"]) is int
            and j["id"] > 0
            and j["run_id"] == ident
            and type(j["run_attempt"]) is int
            and j["run_attempt"] == attempt
            and j["head_sha"] == base
            and j["status"] == "completed"
            for j in jobs
        )
    )


def branch_rules():
    rules = api.github("/rules/branches/main")
    expected = {n for n, v in api.CHECKS.items() if v == "success"}
    require(
        any(
            r["type"] == "required_status_checks"
            and r["parameters"]["strict_required_status_checks_policy"] is True
            and expected
            <= {
                c["context"]
                for c in r["parameters"]["required_status_checks"]
                if c["integration_id"] == 15368
            }
            for r in rules
        )
    )


def proposal(number, base, head):
    pr = api.github(f"/pulls/{number}")
    require(
        pr["head"]["sha"] == head
        and re.fullmatch(r"dependabot/npm_and_yarn/biome-patch-[a-z0-9-]+", pr["head"]["ref"])
        and pr["base"]["sha"] == base
        and pr["mergeable"] is True
        and pr["mergeable_state"] == "clean"
        and pr["changed_files"] == 2
        and pr["locked"] is False
        and pr["requested_reviewers"] == []
        and pr["requested_teams"] == []
        and all(label["name"] in {"dependencies", "javascript"} for label in pr["labels"])
        and pr["review_comments"] == 0
        and api.github(f"/pulls/{number}/reviews?per_page=1") == []
    )
    if pr["comments"] != 0:
        require(type(pr["comments"]) is int and 0 < pr["comments"] < 10)
        comments = api.github(f"/issues/{number}/comments?per_page=10")
        require(
            len(comments) == pr["comments"]
            and all(
                c["user"]["id"] == 5209147 and c["body"] == "@dependabot rebase" for c in comments
            )
        )


def blob(sha):
    require(re.fullmatch("[0-9a-f]{40}", sha))
    data = api.github(f"/git/blobs/{sha}")
    require(data["sha"] == sha and data["encoding"] == "base64" and data["size"] <= 600000)
    raw = base64.b64decode(data["content"].replace("\n", ""), validate=True)
    digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    require(len(raw) == data["size"] and digest == sha)
    return raw


def source_pair(base, head):
    return checked_files(base, head, FILES, FILES)


def checked_files(base, head, files, changed):
    # Compare entire root trees. Unchanged subtree IDs cover all nested paths.
    trees = []
    for sha in (base, head):
        obj = api.github(f"/git/trees/{sha}")
        rows = {item["path"]: item for item in obj["tree"]}
        require(obj["truncated"] is False and len(rows) == len(obj["tree"]))
        require(all(rows[k]["type"] == "blob" and rows[k]["mode"] == "100644" for k in files))
        trees.append(rows)
    original, proposed = trees
    require(original.keys() == proposed.keys())
    require({key for key in original if original[key] != proposed[key]} == changed)
    return tuple({k: blob(t[k]["sha"]) for k in files} for t in trees)


def reviewer_config(provider):
    model = os.environ[provider.upper() + "_MODEL"]
    key = os.environ[provider.upper() + "_API_KEY"]
    # Match the key forms accepted during enrollment. Never send a swapped key
    # to the other provider or echo a key-shaped model name in the summary.
    prefixes = {"openai": ("sk-",), "gemini": ("AIza", "AQ.")}
    require(re.fullmatch(r"[a-zA-Z0-9.-]{1,72}", model))
    require(not any(model.startswith(group) for group in prefixes.values()))
    require(key.startswith(prefixes[provider]) and re.fullmatch(r"[!-~]{20,512}", key))
    return model, key


def token_counts(response, model):
    """Report only bounded, consistent counters. Usage never determines the vote."""
    unavailable = "token counts unavailable"
    if not isinstance(response, dict) or response.get("model") != model:
        return unavailable
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return unavailable
    prompt, completion, total = (
        usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    )
    if (
        any(type(value) is not int for value in (prompt, completion, total))
        or not 1 <= prompt <= 8192
        or not 1 <= completion <= 1024
        or total != prompt + completion
    ):
        return unavailable
    return f"{prompt} input tokens · {completion} output tokens"


def measured_request(provider, key, payload):
    host, path, _ = PROVIDERS[provider]
    response = None
    started = monotonic_ns()
    try:
        response = api.request(host, path, key, payload)
        return response
    finally:
        elapsed = (monotonic_ns() - started) // 1_000_000
        print(f"- {provider} · {elapsed} ms · {token_counts(response, payload['model'])}")


def critique(provider, facts):
    focus = PROVIDERS[provider][2]
    model, key = reviewer_config(provider)
    response = measured_request(
        provider,
        key,
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": f"Independently assess {focus} for this verified development patch. "
                    'Return JSON only. Use {"risk":"hold"} for unresolved risk or uncertainty, or '
                    '{"risk":"clear"} if there is no additional concern in the supplied facts. '
                    "You do not authorize changes. No tools.",
                },
                {"role": "user", "content": json.dumps(facts, sort_keys=True)},
            ],
            "response_format": {"type": "json_object"},
            **(
                {"store": False, "max_completion_tokens": 1024}
                if provider == "openai"
                else {"max_tokens": 1024}
            ),
        },
    )
    (choice,) = response["choices"]
    message = choice["message"]
    require(
        response["model"] == model
        and choice["finish_reason"] == "stop"
        and message["role"] == "assistant"
        and not message.get("tool_calls")
        and not message.get("refusal")
        and not message.get("function_call")
    )
    # Only the two exact decisions are valid, with JSON whitespace.
    vote = re.fullmatch(
        r'[ \t\r\n]*\{[ \t\r\n]*"risk"[ \t\r\n]*:[ \t\r\n]*"(clear|hold)"[ \t\r\n]*\}[ \t\r\n]*',
        message["content"],
    )
    require(vote)
    if vote[1] == "hold":
        raise HoldError(f"{provider} requested a hold.")
    print(f"{provider} / {model} · {RUBRIC} · no additional concern")


class PublicationError(Exception):
    """A write was attempted. A pre-publication hold is no longer accurate."""


def request_squash(number, head):
    # The trusted publisher job has no provider keys, caches or candidate files.
    slug = os.environ["GITHUB_REPOSITORY"]
    with closing(http.client.HTTPSConnection("api.github.com", timeout=12)) as conn:
        conn.request(
            "PUT",
            f"/repos/{slug}/pulls/{number}/merge",
            body=json.dumps({"sha": head, "merge_method": "squash"}),
            headers={
                "Authorization": "Bearer " + os.environ["GH_TOKEN"],
                "User-Agent": "workbench-maintenance",
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        require(response.status == 200)
        raw = response.read(16385)
        require(len(raw) <= 16384)
        result = json.loads(raw, object_pairs_hook=api.unique_object)
        require(result["merged"] is True and re.fullmatch("[0-9a-f]{40}", result["sha"]))
        return result["sha"]


def commit_tree(sha):
    commit = api.github(f"/git/commits/{sha}")
    (parent,) = commit["parents"]
    require(commit["sha"] == sha and parent["sha"] == os.environ["GITHUB_SHA"])
    tree = commit["tree"]["sha"]
    require(re.fullmatch("[0-9a-f]{40}", tree))
    return tree


def merge(number, head):
    print(f"Checking publication of PR #{number} revision {head}.")
    try:
        receipt = request_squash(number, head)
    except (OSError, http.client.IncompleteRead):
        # A lost response can follow a successful write. Only read from here on.
        receipt = None
    pr = api.github(f"/pulls/{number}")
    merged = pr["merge_commit_sha"]
    require(
        pr["number"] == int(number)
        and pr["state"] == "closed"
        and pr["merged"] is True
        and pr["head"]["sha"] == head
        and pr["base"]["ref"] == "main"
        and re.fullmatch("[0-9a-f]{40}", merged)
        and (receipt is None or receipt == merged)
    )
    require(commit_tree(head) == commit_tree(merged))
    require(api.github("/git/ref/heads/main")["object"]["sha"] == merged)
    require(merged not in {head, os.environ["GITHUB_SHA"]})
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        print(f"merged={merged}", file=output)
    print(f"Verified PR #{number} revision {head} and matching tree on main at {merged}.")


def verify_publication():
    """Inspect one dispatched run. A later green run cannot stand in for this one."""
    merged, receipt = os.environ["MERGED_SHA"], os.environ["CI_RUN_ID"]
    require(
        re.fullmatch("[0-9a-f]{40}", merged)
        and merged != os.environ["GITHUB_SHA"]
        and re.fullmatch("[1-9][0-9]{0,17}", receipt)
    )
    ident = int(receipt)
    for poll in range(60):
        if poll:
            sleep(20)
        run = api.github(f"/actions/runs/{ident}")
        require(
            run["id"] == ident
            and run["workflow_id"] == 314057458
            and run["event"] == "workflow_dispatch"
            and run["run_attempt"] == 1
            and run["head_branch"] == "main"
            and run["head_sha"] == merged
        )
        if run["status"] == "completed":
            require(run["conclusion"] == "success")
            main_ci(merged, dispatch=ident)
            require(api.github("/git/ref/heads/main")["object"]["sha"] == merged)
            print(f"Verified main CI run {ident} on published commit {merged}.")
            return
        require(
            run["status"] in {"queued", "in_progress", "waiting", "requested", "pending"}
            and run["conclusion"] is None
        )
    raise TimeoutError


def require_recent_proof(head):
    stamp = os.environ["PROOF_TIME"]
    require(
        os.environ["VERIFIED_HEAD"] == head
        and re.fullmatch("[0-9]{1,12}", stamp)
        and 0 <= time() - int(stamp) <= 1800
    )


def check_advisories(version, *, tool):
    """Only trusted package rosters. GitHub excludes malware unless requested."""
    require(re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version))
    if tool == "ruff":
        ecosystem, names = "pip", ("ruff",)
    else:
        require(tool == "biome")
        import biome_proof

        ecosystem, names = "npm", biome_proof.NAMES
    packages = ",".join(f"{name}@{version}" for name in names)
    for kind in ("reviewed", "malware"):
        query = urlencode(
            {"ecosystem": ecosystem, "type": kind, "per_page": 1, "affects": packages}
        )
        with checking(f"GitHub {kind} advisory check unavailable."):
            rows = api.request("api.github.com", "/advisories?" + query, os.environ["GH_TOKEN"])
            require(isinstance(rows, list))
        if rows:
            raise HoldError(f"GitHub returned a {kind} advisory for this release.")


def publish(number):
    import biome_proof

    require(os.environ["STAGE"] == "merge")
    stamp = evidence(number)
    base, head, _ = stamp
    require_recent_proof(head)
    version = api.patch(base, head)["to"]
    check_advisories(version, tool="biome")
    with checking("npm advisory check unavailable."):
        if biome_proof.has_npm_advisories(version):
            raise HoldError("npm returned an advisory for this release.")
    require(evidence(number) == stamp)
    require_recent_proof(head)
    try:
        merge(number, head)
    except Exception:
        raise PublicationError from None


def review(number, phase):
    if phase == "publish":
        publish(number)
        return
    stamp = evidence(number)
    base, head, run = stamp
    print(f"PR #{number} · base {base} · head {head} · CI {run} · {RUBRIC}")
    if phase == "prove":
        import biome_proof

        started = int(time())
        with checking("Check changed paths, file modes and blob integrity."):
            pair = source_pair(base, head)
        with checking("Check package age, provenance, lockfile reconstruction and advisories."):
            facts = biome_proof.verify(*pair)
        require(
            facts["lock_contents_and_publisher_verified"] is True
            and facts["artifact_count"] == 11
            and facts["age_days_minimum"] >= 14
            and facts["advisory_count"] == 0
        )
        check_advisories(facts["to"], tool="biome")
        require(evidence(number) == stamp)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            print(f"head={head}", file=output)
            print(f"issued={started}", file=output)
        print("Verified exact files, registry, build provenance, release age and advisories.")
        return
    require(
        phase == "critique"
        and os.environ["STAGE"] in {"review", "merge"}
        and os.environ["VERIFIED_HEAD"] == head
    )
    patch = api.patch(base, head)
    facts = {name: patch[name] for name in ("development_tool", "from", "to", "lock_lines_changed")}
    facts.update(
        verified_artifacts=11,
        minimum_release_age_days=14,
        known_advisories=0,
        checks_passed=5,
        exact_reconstruction=True,
        verified_publisher=True,
    )
    with checking("Check both keys and model IDs in the reviewer configuration."):
        for provider in PROVIDERS:
            reviewer_config(provider)
    for provider in PROVIDERS:
        require_recent_proof(head)
        with checking(f"{provider} review unavailable or invalid."):
            critique(provider, facts)
        require(evidence(number) == stamp)
    require_recent_proof(head)


def main(phase):
    if phase == "verify":
        try:
            verify_publication()
        except Exception:
            print(
                "Published commit has unconfirmed CI. Inspect the dispatched run and main. "
                "Do not repeat the merge."
            )
            return 1
        return 0
    try:
        review(os.environ["PR_NUMBER"], phase)
    except PublicationError:
        print(
            "Publication unconfirmed. The merge may have landed. Do not retry. Inspect PR and main."
        )
        return 1
    except HoldError as exc:
        print(f"Held. {exc}")
        return 1
    except Exception:
        print("Held. Check trigger, configuration and proof expiry.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

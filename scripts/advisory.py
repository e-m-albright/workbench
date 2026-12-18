"""Owner-dispatched public dependency triage. Never approve, merge or execute a PR."""

import http.client
import json
import os
import re
import sys

CHECKS = {
    "check": "success",
    "dependency-review": "success",
    "Dependency audit": "success",
    "Secret scan": "success",
    "macOS restricted-agent boundary": "success",
    "suggest-repair": "skipped",
}
BOT = 49699333
MODEL = "gpt-5.4-mini-2026-03-17"
RUBRIC = "workbench-patch-v1"


def require(condition):
    if not condition:
        raise ValueError("Incomplete evidence")


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def request(host, path, token, payload=None):
    # Fixed TLS hosts, no redirect handling, no retries, bounded bodies.
    require(token)
    connection = http.client.HTTPSConnection(host, timeout=12)
    try:
        connection.request(
            "POST" if payload else "GET",
            path,
            body=json.dumps(payload).encode() if payload else None,
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": "workbench-advisory",
                "Content-Type": "application/json",
            },
        )
        response = connection.getresponse()
        require(response.status == 200)
        raw = response.read(1_000_001)
        require(len(raw) < 1_000_001)
        return json.loads(raw, object_pairs_hook=unique_object)
    finally:
        connection.close()


def github(path):
    return request(
        "api.github.com", f"/repos/{os.environ['GITHUB_REPOSITORY']}{path}", os.environ["GH_TOKEN"]
    )


def revision(number):
    base = os.environ["GITHUB_SHA"]
    require(github("/git/ref/heads/main")["object"]["sha"] == base)
    pr = github(f"/pulls/{number}")
    user, head = pr["user"], pr["head"]
    require(
        pr["state"] == "open"
        and pr["draft"] is False
        and pr["number"] == int(number)
        and pr["commits"] == 1
        and user["id"] == BOT
        and user["type"] == "Bot"
        and user["login"] == "dependabot[bot]"
        and head["ref"].startswith("dependabot/")
        and pr["base"]["ref"] == "main"
        and pr["base"]["sha"] == base
        and all(
            ref["repo"]["id"] == int(os.environ["GITHUB_REPOSITORY_ID"])
            and ref["repo"]["full_name"] == os.environ["GITHUB_REPOSITORY"]
            for ref in (head, pr["base"])
        )
        and re.fullmatch("[0-9a-f]{40}", head["sha"])
    )
    return base, head["sha"]


def signed_commit(base, head):
    commit = github(f"/commits/{head}")
    verification = commit["commit"]["verification"]
    (parent,) = commit["parents"]
    require(
        commit["sha"] == head
        and parent["sha"] == base
        and commit["author"]["id"] == BOT
        and commit["committer"]["id"] == 19864447  # GitHub web-flow
        and verification["verified"] is True
        and verification["reason"] == "valid"
    )
    return commit


def patch(base, head):
    commit = signed_commit(base, head)
    manifest, lock = sorted(commit["files"], key=lambda f: f["filename"])
    require(
        manifest["filename"] == "package.json"
        and lock["filename"] == "pnpm-lock.yaml"
        and manifest["status"] == lock["status"] == "modified"
        and manifest["changes"] == 2
        and type(lock["changes"]) is int
        and 0 < lock["changes"] <= 120
    )
    before, after = [s for s in manifest["patch"].splitlines() if s.startswith(("+", "-"))]
    pattern = r'    "@biomejs/biome": "(\d{1,4}\.\d{1,4})\.(\d{1,4})",'
    old = re.fullmatch("-" + pattern, before, re.ASCII)
    new = re.fullmatch(r"\+" + pattern, after, re.ASCII)
    require(old and new and old[1] == new[1] and int(new[2]) == int(old[2]) + 1)
    return {
        "development_tool": "@biomejs/biome",
        "from": ".".join(old.groups()),
        "to": ".".join(new.groups()),
        "lock_lines_changed": lock["changes"],
        "lock_contents_and_publisher_verified": False,
    }


def ci(number, base, head):
    return verify_ci(number, base, head, workflow_id=314057458, checks=CHECKS)


def private_project(env, key, field):
    """Only trusted workflow constants can describe a separate private project."""
    config = json.loads(env[key], object_pairs_hook=unique_object)
    require(set(config) == {"repository", "workflow", "jobs", field})
    jobs = config["jobs"]
    require(
        type(config["repository"]) is int
        and str(config["repository"]) == env["GITHUB_REPOSITORY_ID"]
        and env["GITHUB_REPOSITORY_ID"] not in {"1301838732", "402535870"}
        and type(config["workflow"]) is int
        and config["workflow"] > 0
        and isinstance(jobs, list)
        and 1 <= len(jobs) <= 10
        and all(
            isinstance(name, str) and 0 < len(name) <= 100 and name == name.strip() for name in jobs
        )
        and len(set(jobs)) == len(jobs)
    )
    repo = github("")
    require(
        repo["private"] is True
        and repo["id"] == config["repository"]
        and repo["full_name"] == env["GITHUB_REPOSITORY"]
    )
    return config


def build_check(rows, build, run, number, base, head):
    """Match exactly one separate hosting check to the same proposed revision."""
    (row,) = [r for r in rows if r["app"]["id"] != 15368]
    (pr,) = row["pull_requests"]
    require(
        set(build) == {"name", "slug", "id"}
        and type(build["id"]) is int
        and build["id"] > 0
        and row["app"]["id"] == build["id"]
        and row["app"]["slug"] == build["slug"]
        and row["name"] == build["name"]
        and type(row["id"]) is int
        and row["id"] > 0
        and type(row["check_suite"]["id"]) is int
        and row["check_suite"]["id"] != run["check_suite_id"]
        and row["head_sha"] == head
        and row["status"] == "completed"
        and row["conclusion"] == "success"
        and pr["number"] == int(number)
        and pr["base"]["ref"] == "main"
        and pr["base"]["sha"] == base
        and pr["head"]["sha"] == head
        and all(
            pr[k]["repo"]["id"] == int(os.environ["GITHUB_REPOSITORY_ID"]) for k in ("base", "head")
        )
    )
    return row["id"]


def verify_ci(
    number, base, head, *, workflow_id, checks, workflow_path=".github/workflows/ci.yml", build=None
):
    runs = github(f"/actions/runs?event=pull_request&head_sha={head}&per_page=2")
    (run,) = runs["workflow_runs"]
    (pr,) = run["pull_requests"]
    require(
        runs["total_count"] == 1
        and run["event"] == "pull_request"
        and run["workflow_id"] == workflow_id
        and run["path"] == workflow_path
        and run["status"] == "completed"
        and run["conclusion"] == "success"
        and run["run_attempt"] == 1
        and run["head_sha"] == pr["head"]["sha"] == head
        and pr["base"]["sha"] == base
        and pr["number"] == int(number)
        and type(run["id"]) is int
        and type(run["check_suite_id"]) is int
    )
    result = github(f"/commits/{head}/check-runs?filter=all&per_page=100")
    rows = result["check_runs"]
    require(result["total_count"] == len(rows))
    if build is not None:
        build_id = build_check(rows, build, run, number, base, head)
        rows = [r for r in rows if r["app"]["id"] == 15368]
        require(all(row["id"] != build_id for row in rows))
    require(
        len(rows) == len(checks)
        and {r["name"]: r["conclusion"] for r in rows} == checks
        and all(
            r["app"]["id"] == 15368
            and r["status"] == "completed"
            and r["head_sha"] == head
            and r["check_suite"]["id"] == run["check_suite_id"]
            for r in rows
        )
    )
    # A suite identifies the app's checks on a revision. Bind each one to
    # the actual jobs of this workflow attempt, independent of API ordering.
    check_root = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/check-runs/"
    links = {r["name"]: r["url"] for r in rows}
    attempt = github(f"/actions/runs/{run['id']}/attempts/1/jobs?per_page=10")
    jobs = attempt["jobs"]
    require(
        attempt["total_count"] == len(jobs) == len(checks)
        and all(type(r["id"]) is int and r["url"] == f"{check_root}{r['id']}" for r in rows)
        and len(set(links.values())) == len(checks)
        and {j["name"]: j["conclusion"] for j in jobs} == checks
        and all(
            j["run_id"] == run["id"]
            and j["run_attempt"] == 1
            and j["head_sha"] == head
            and j["status"] == "completed"
            and j["check_run_url"] == links[j["name"]]
            for j in jobs
        )
    )
    return run["id"] if build is None else (run["id"], build_id)


def advise(facts):
    priorities = {
        "lockfile": "Rebuild the lockfile and compare every changed dependency and hash.",
        "publisher": "Verify package publisher identities and signed build provenance.",
        "compatibility": "Review the tool's CLI compatibility and platform packages.",
        "uncertain": "Insufficient evidence. Request a manual supply chain review.",
    }
    result = request(
        "api.openai.com",
        "/v1/chat/completions",
        os.environ["MAINTENANCE_OPENAI_KEY"],
        {
            "model": MODEL,
            "store": False,
            "reasoning_effort": "none",
            "max_completion_tokens": 80,
            "messages": [
                {
                    "role": "developer",
                    "content": (
                        "Prioritize the next manual check for a signed Dependabot PR. "
                        "CI passed but package integrity is unproven. Consider lockfile churn, "
                        "native binaries and version risk. Choose uncertain if ambiguous."
                    ),
                },
                {"role": "user", "content": json.dumps(facts)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "triage",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {"priority": {"type": "string", "enum": list(priorities)}},
                        "required": ["priority"],
                        "additionalProperties": False,
                    },
                },
            },
        },
    )
    (choice,) = result["choices"]
    message = choice["message"]
    require(
        result["model"] == MODEL
        and choice["finish_reason"] == "stop"
        and message["role"] == "assistant"
        and not message.get("refusal")
        and not message.get("tool_calls")
    )
    answer = json.loads(message["content"])
    require(
        isinstance(answer, dict)
        and set(answer) == {"priority"}
        and answer["priority"] in priorities
    )
    return f"Advisory priority from `{MODEL}`. " + priorities[answer["priority"]]


def review(number, paid):
    require(re.fullmatch("[1-9][0-9]{0,8}", number))
    base, head = revision(number)
    facts = patch(base, head)
    run = ci(number, base, head)
    require(revision(number) == (base, head))
    note = "No model requested."
    if paid:
        note = advise(facts)
        require(ci(number, base, head) == run and revision(number) == (base, head))
    return (
        f"### Hold for review · PR #{number}\n\n"
        f"Signed Dependabot update to Biome from {facts['from']} to {facts['to']}. "
        f"The lockfile changed by {facts['lock_lines_changed']} lines. "
        f"Five checks passed in CI run {run}. Artifact integrity, age, provenance and "
        "lockfile contents remain unverified.\n\n"
        f"{note}\n\nBase `{base}` · Head `{head}` · Rubric `{RUBRIC}`\n"
    )


if __name__ == "__main__":
    try:
        mode = os.environ["ADVICE"]
        require(mode in {"true", "false"})
        print(review(os.environ["PR_NUMBER"], mode == "true"))
    except (
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        ValueError,
        OSError,
        http.client.HTTPException,
    ):
        # Provider errors and response payloads may contain sensitive or untrusted text.
        print("### Hold for review\n\nEvidence was missing, stale, unsupported or unverifiable.")
        sys.exit("Review stopped. No approval was issued.")

"""Automated review of one exact Workbench development-tool patch after CI."""

import base64
import hashlib
import http.client
import json
import os
import re
import sys
from contextlib import closing
from pathlib import Path
from time import time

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


def evidence(number):
    env = os.environ
    require(
        re.fullmatch("[1-9][0-9]{0,8}", number)
        and env["GITHUB_REPOSITORY_ID"] == "1301838732"
        and env["GITHUB_EVENT_NAME"] == "workflow_run"
        and env["GITHUB_RUN_ATTEMPT"] == "1"
        and env["GITHUB_REF"] == "refs/heads/main"
    )
    base, head = api.revision(number)
    require(base == env["GITHUB_SHA"])
    api.patch(base, head)
    run = api.ci(number, base, head)
    require(str(run) == env["TRIGGER_ID"])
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
    pr = api.github(f"/pulls/{number}")
    require(
        pr["head"]["sha"] == head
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
    return base, head, run


def blob(sha):
    require(re.fullmatch("[0-9a-f]{40}", sha))
    data = api.github(f"/git/blobs/{sha}")
    require(data["sha"] == sha and data["encoding"] == "base64" and data["size"] <= 600000)
    raw = base64.b64decode(data["content"].replace("\n", ""), validate=True)
    digest = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
    require(len(raw) == data["size"] and digest == sha)
    return raw


def source_pair(base, head):
    # Compare entire root trees. Unchanged subtree IDs cover all nested paths.
    trees = []
    for sha in (base, head):
        obj = api.github(f"/git/trees/{sha}")
        rows = {item["path"]: item for item in obj["tree"]}
        require(obj["truncated"] is False and len(rows) == len(obj["tree"]))
        require(all(rows[k]["type"] == "blob" and rows[k]["mode"] == "100644" for k in FILES))
        trees.append(rows)
    original, proposed = trees
    require(original.keys() == proposed.keys())
    require({key for key in original if original[key] != proposed[key]} == FILES)
    return tuple({k: blob(t[k]["sha"]) for k in FILES} for t in trees)


def critique(provider, facts):
    host, path, focus = PROVIDERS[provider]
    model = os.environ[provider.upper() + "_MODEL"]
    require(re.fullmatch(r"[a-zA-Z0-9.-]{1,72}", model))
    response = api.request(
        host,
        path,
        os.environ[provider.upper() + "_API_KEY"],
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": f"Independently assess {focus} for this verified development patch. "
                    'Return only {"risk":"hold"} for unresolved risk or uncertainty, or '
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
        and re.fullmatch(r'\s*\{\s*"risk"\s*:\s*"clear"\s*\}\s*', message["content"])
    )
    print(f"{provider} / {model} · {RUBRIC} · no additional concern")


def merge(number, head):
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
        result = json.loads(response.read(16384))
        require(result["merged"] is True and re.fullmatch("[0-9a-f]{40}", result["sha"]))
        print(f"Merged verified revision {head} at {result['sha']}.")


def require_recent_proof(head):
    stamp = os.environ["PROOF_TIME"]
    require(
        os.environ["VERIFIED_HEAD"] == head
        and re.fullmatch("[0-9]{1,12}", stamp)
        and 0 <= time() - int(stamp) <= 1800
    )


def publish(number):
    require(os.environ["STAGE"] == "merge")
    _, head, _ = evidence(number)
    require_recent_proof(head)
    merge(number, head)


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
        facts = biome_proof.verify(*source_pair(base, head))
        require(
            facts["lock_contents_and_publisher_verified"] is True
            and facts["artifact_count"] == 11
            and facts["age_days_minimum"] >= 14
            and facts["advisory_count"] == 0
        )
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
    for provider in PROVIDERS:
        require_recent_proof(head)
        critique(provider, facts)
        require(evidence(number) == stamp)


if __name__ == "__main__":
    try:
        review(os.environ["PR_NUMBER"], sys.argv[1])
    except Exception:
        # Never display responses from APIs or retry a potentially completed write.
        sys.exit(
            "Held. Check current PR, required rules, evidence and provider status before retry."
        )

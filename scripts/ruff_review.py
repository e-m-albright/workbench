"""Read-only Ruff evidence from trusted main. Never execute, approve or merge a proposal."""

import http.client
import os
import re
import sys
import tomllib
from contextlib import closing
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maintenance
import ruff_proof

api = maintenance.api
require = api.require
checking = maintenance.checking


def release_record(version):
    # Construct the URL only from the trusted base version. No credentials,
    # redirects, artifact downloads or URLs supplied by a proposal.
    require(re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", version))
    with closing(http.client.HTTPSConnection("pypi.org", timeout=12)) as client:
        client.request(
            "GET", f"/pypi/ruff/{version}/json", headers={"User-Agent": "workbench-review"}
        )
        response = client.getresponse()
        require(
            response.status == 200
            and response.getheader("Content-Type", "").split(";")[0] == "application/json"
        )
        return response.read(512_001)


def project_revisions(base, head, directory):
    # The Git trees API is nonrecursive. Verify the whole outer tree before
    # asking for the two nested trees, including the modes of both entries.
    trees = []
    for rev in (base, head):
        tree = api.github(f"/git/trees/{rev}")
        entries = {row["path"]: row for row in tree["tree"]}
        require(tree["truncated"] is False and len(entries) == len(tree["tree"]))
        item = entries.pop(directory)
        require(
            item["mode"] == "040000"
            and item["type"] == "tree"
            and re.fullmatch("[0-9a-f]{40}", item["sha"])
        )
        trees.append((entries, item["sha"]))
    (old, first), (new, second) = trees
    require(old == new and first != second)
    return first, second


def cli_floor(before, after):
    """Account for just a dev minimum and its matching uv metadata line."""
    manifest = before["pyproject.toml"]
    dev = tomllib.loads(manifest.decode())["dependency-groups"]["dev"]
    (requirement,) = [r for r in dev if r.startswith("ruff>=")]
    minimum = requirement.removeprefix("ruff>=")
    version = ruff_proof.next_version(before["uv.lock"])
    previous = version.rsplit(".", 1)[0]
    require(re.fullmatch(re.escape(previous) + r"\.(0|[1-9][0-9]{0,3})", minimum))
    require(int(minimum.split(".")[-1]) < int(version.split(".")[-1]))
    old = f'    "ruff>={minimum}",\n'.encode()
    new = f'    "ruff>={version}",\n'.encode()
    require(manifest.count(old) == 1 and after["pyproject.toml"] == manifest.replace(old, new))
    require(
        "ruff>=" + version
        in tomllib.loads(after["pyproject.toml"].decode())["dependency-groups"]["dev"]
    )
    old_spec = f'    {{ name = "ruff", specifier = ">={minimum}" }},\n'.encode()
    new_spec = f'    {{ name = "ruff", specifier = ">={version}" }},\n'.encode()
    require(before["uv.lock"].count(old_spec) == 1 and after["uv.lock"].count(new_spec) == 1)
    # The standard proof still has to reconstruct every remaining byte.
    return {"pyproject.toml": manifest, "uv.lock": after["uv.lock"].replace(new_spec, old_spec)}


def check_cli(number, base, head):
    return api.verify_ci(
        number,
        base,
        head,
        workflow_id=245255570,
        checks={"lint": "success", "cli": "success", "gitleaks": "success"},
    )


def project_policy(env):
    """Read constants supplied by the trusted workflow, never by a PR."""
    repo_id = env["GITHUB_REPOSITORY_ID"]
    if repo_id in {"1301838732", "402535870"}:
        require("RUFF_PROJECT" not in env)
        return ("cli", check_cli) if repo_id == "402535870" else ("", api.ci)

    config = api.private_project(env, "RUFF_PROJECT", "directory")
    directory, jobs = config["directory"], config["jobs"]
    require(directory == "" or re.fullmatch("[a-z][a-z0-9_-]{0,63}", directory))
    return directory, partial(
        api.verify_ci,
        workflow_id=config["workflow"],
        workflow_path=".github/workflows/checks.yml",
        checks=dict.fromkeys(jobs, "success"),
    )


def verified_files(base, head, directory, allow_floor):
    commit = api.signed_commit(base, head)
    files = commit["files"]
    prefix = directory + "/" if directory else ""
    names = {entry["filename"] for entry in files}
    require(len(names) == len(files) and all(entry["status"] == "modified" for entry in files))
    changed = {"uv.lock"}
    if directory:
        base, head = project_revisions(base, head, directory)
        if allow_floor and "cli/pyproject.toml" in names:
            changed.add("pyproject.toml")
    require(names == {prefix + name for name in changed})
    before, after = maintenance.checked_files(base, head, ruff_proof.FILES, changed)
    minimum_changed = "pyproject.toml" in changed
    if minimum_changed:
        after = cli_floor(before, after)
    return before, after, minimum_changed


def review(now):
    with checking("Check the event and current Dependabot revision."):
        env = os.environ
        number = env["PR_NUMBER"]
        require(
            re.fullmatch("[1-9][0-9]{0,8}", number)
            and env["GITHUB_EVENT_NAME"] == "workflow_run"
            and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main"
        )
        directory, ci = project_policy(env)
        branch = "dependabot/uv/" + (directory + "/" if directory else "")
        base, head = api.revision(number)
        require(re.fullmatch("[0-9a-f]{40}", base))
        pr = api.github(f"/pulls/{number}")
        require(
            pr["head"]["sha"] == head
            and re.fullmatch(branch + r"ruff-patch-[a-z0-9-]+", pr["head"]["ref"])
        )
    with checking("Check the signature, parent, file modes and exact dependency changes."):
        before, after, minimum_changed = verified_files(
            base, head, directory, env["GITHUB_REPOSITORY_ID"] == "402535870"
        )
    with checking("Check required jobs and the first CI attempt."):
        run = ci(number, base, head)
        require(str(run) == env["TRIGGER_ID"])
    with checking("Check the next Ruff release and PyPI availability."):
        release = release_record(ruff_proof.next_version(before["uv.lock"]))
    with checking("Check release age, advisories, artifact roster and lockfile bytes."):
        facts = ruff_proof.verify(before, after, release, now=now)
    maintenance.check_advisories(facts["to"], tool="ruff")
    with checking("Check whether main, the proposal or its checks changed."):
        require(api.revision(number) == (base, head) and ci(number, base, head) == run)
    scope = "Lockfile and matching development minimum." if minimum_changed else "Lockfile only."
    return (
        f"{scope}\n\n"
        f"Ruff {facts['from']} to {facts['to']} matched PyPI metadata for "
        f"{facts['artifact_count']} files. Newest is {facts['age_days_minimum']} days old.\n\n"
        f"Base `{base}` and head `{head}` passed CI run {run}.\n\n"
        "GitHub returned no reviewed or malware advisories for this Ruff version.\n\n"
        "Read-only evidence. The publisher remains unverified. No approval or merge."
    )


def main(*, now=None):
    try:
        print(review(now or datetime.now(UTC)))
    except maintenance.HoldError as error:
        print("Held.", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

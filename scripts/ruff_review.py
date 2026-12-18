"""Read-only Ruff evidence from trusted main. Never execute, approve or merge a proposal."""

import http.client
import os
import re
import sys
from contextlib import closing
from datetime import UTC, datetime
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


def review(now):
    with checking("Check the event and current Dependabot revision."):
        env = os.environ
        number = env["PR_NUMBER"]
        require(
            re.fullmatch("[1-9][0-9]{0,8}", number)
            and env["GITHUB_REPOSITORY_ID"] == "1301838732"
            and env["GITHUB_EVENT_NAME"] == "workflow_run"
            and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main"
        )
        base, head = api.revision(number)
        require(re.fullmatch("[0-9a-f]{40}", base))
        pr = api.github(f"/pulls/{number}")
        require(
            pr["head"]["sha"] == head
            and re.fullmatch(r"dependabot/uv/ruff-patch-[a-z0-9-]+", pr["head"]["ref"])
        )
    with checking("Check the signature, parent, file modes and exact lock-only change."):
        commit = api.signed_commit(base, head)
        (change,) = commit["files"]
        require(change["filename"] == "uv.lock" and change["status"] == "modified")
        before, after = maintenance.checked_files(base, head, ruff_proof.FILES, {"uv.lock"})
    with checking("Check the five required jobs and first CI attempt."):
        run = api.ci(number, base, head)
        require(str(run) == env["TRIGGER_ID"])
    with checking("Check the next Ruff release and PyPI availability."):
        release = release_record(ruff_proof.next_version(before["uv.lock"]))
    with checking("Check release age, advisories, artifact roster and lockfile bytes."):
        facts = ruff_proof.verify(before, after, release, now=now)
    maintenance.check_advisories(facts["to"], tool="ruff")
    with checking("Check whether main, the proposal or its checks changed."):
        require(api.revision(number) == (base, head) and api.ci(number, base, head) == run)
    return (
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

"""Read-only Biome evidence for a private project with a separate build provider."""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import biome_proof
import maintenance

api = maintenance.api
require = api.require


def review():
    with maintenance.checking("Check the trusted workflow and current Dependabot revision."):
        env = os.environ
        number = env["PR_NUMBER"]
        require(
            re.fullmatch("[1-9][0-9]{0,8}", number)
            and env["GITHUB_EVENT_NAME"] == "workflow_run"
            and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main"
        )
        config = api.private_project(env, "BIOME_PROJECT", "build")
        base, head = api.revision(number)
        pr = api.github(f"/pulls/{number}")
        require(
            re.fullmatch("[0-9a-f]{40}", base)
            and pr["head"]["sha"] == head
            and re.fullmatch(r"dependabot/npm_and_yarn/biome-patch-[a-z0-9-]+", pr["head"]["ref"])
        )
    with maintenance.checking("Check the signature, file modes and exact file set."):
        files = api.signed_commit(base, head)["files"]
        require(
            len(files) == 2
            and {f["filename"] for f in files} == maintenance.FILES
            and all(f["status"] == "modified" for f in files)
        )
        before, after = maintenance.source_pair(base, head)

    def ci():
        return api.verify_ci(
            number,
            base,
            head,
            workflow_id=config["workflow"],
            checks=dict.fromkeys(config["jobs"], "success"),
            build=config["build"],
        )

    with maintenance.checking("Check the first CI attempt and independent build."):
        evidence = ci()
        require(str(evidence[0]) == env["TRIGGER_ID"])
    with maintenance.checking("Verify lockfile, package age, signatures and npm advisories."):
        facts = biome_proof.verify(before, after)
    maintenance.check_advisories(facts["to"], tool="biome")
    with maintenance.checking("Check whether main, the PR or its build changed."):
        require(api.revision(number) == (base, head) and ci() == evidence)
    return (
        f"Biome {facts['from']} to {facts['to']}. "
        f"Verified {facts['artifact_count']} signed packages. "
        f"CI run {evidence[0]} and build check {evidence[1]} passed for {head} against {base}. "
        "Read-only evidence. No approval or merge."
    )


def main():
    try:
        print(review())
    except maintenance.HoldError as error:
        print("Held.", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

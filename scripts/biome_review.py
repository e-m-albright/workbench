"""Read-only Biome evidence for a private project with a separate build provider."""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import biome_proof
import maintenance

api = maintenance.api
require = api.require


def fingerprint(config, number, base, head, evidence, issued, facts):
    """Bind a trusted proof job's outputs to this run. The digest is not a signature."""
    runner = os.environ["GITHUB_RUN_ID"]
    require(re.fullmatch("[1-9][0-9]{0,18}", runner))
    values = (runner, config, number, base, head, evidence, issued, facts)
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def reviewer_facts(old, count):
    require(re.fullmatch(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}", old))
    prefix, patch = old.rsplit(".", 1)
    require(int(patch) < 9999)
    # This is the complete allowlist for both providers. No GitHub or build identifiers.
    return {
        "development_tool": biome_proof.MAIN,
        "from": old,
        "to": f"{prefix}.{int(patch) + 1}",
        "checks_passed": count,
        "independent_build": True,
        "verified_artifacts": 11,
        "minimum_release_age_days": 14,
        "known_advisories": 0,
        "exact_reconstruction": True,
        "verified_publisher": True,
    }


def review(phase="report"):
    with maintenance.checking("Check the trusted workflow and current Dependabot revision."):
        env = os.environ
        require(
            phase == "report"
            or (phase in {"prove", "critique"} and env["BIOME_REVIEW_STAGE"] == "review")
        )
        if phase == "prove":
            require(
                not any(
                    env.get(provider.upper() + "_API_KEY") for provider in maintenance.PROVIDERS
                )
            )
        started = int(maintenance.time())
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
    if phase != "critique":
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

    def recheck():
        with maintenance.checking("Check whether main, the PR or its build changed."):
            require(api.revision(number) == (base, head) and ci() == evidence)
            if phase == "critique":
                maintenance.require_recent_proof(head)

    if phase == "critique":
        # No registry tooling or candidate code runs in the credentialed job.
        with maintenance.checking("Check the proof receipt and both reviewer configurations."):
            maintenance.require_recent_proof(head)
            facts = reviewer_facts(env["BIOME_PREVIOUS"], len(config["jobs"]))
            receipt = fingerprint(
                config, number, base, head, evidence, int(env["PROOF_TIME"]), facts
            )
            require(receipt == env["BIOME_RECEIPT"])
            for provider in maintenance.PROVIDERS:
                maintenance.reviewer_config(provider)
        maintenance.check_advisories(facts["to"], tool="biome")
        recheck()
        for provider in maintenance.PROVIDERS:
            with maintenance.checking(f"{provider} review unavailable or invalid."):
                maintenance.critique(provider, facts)
            recheck()
        return "Both reviewers returned clear. Read-only evidence. No approval or merge."

    with maintenance.checking("Verify lockfile, package age, signatures and npm advisories."):
        facts = biome_proof.verify(before, after)
    maintenance.check_advisories(facts["to"], tool="biome")
    recheck()
    if phase == "prove":
        with maintenance.checking("Check the verified release facts and save the proof receipt."):
            summary = reviewer_facts(facts["from"], len(config["jobs"]))
            require(
                facts["to"] == summary["to"]
                and facts["lock_contents_and_publisher_verified"] is True
                and facts["artifact_count"] == summary["verified_artifacts"]
                and facts["age_days_minimum"] >= summary["minimum_release_age_days"]
                and facts["advisory_count"] == 0
            )
            receipt = fingerprint(config, number, base, head, evidence, started, summary)
            with Path(env["GITHUB_OUTPUT"]).open("a") as output:
                print("previous=" + summary["from"], file=output)
                print(f"head={head}\nissued={started}\nreceipt={receipt}", file=output)
    return (
        f"Biome {facts['from']} to {facts['to']}. "
        f"Verified {facts['artifact_count']} signed packages. "
        f"CI run {evidence[0]} and build check {evidence[1]} passed for {head} against {base}. "
        "Read-only evidence. No approval or merge."
    )


def main(phase="report"):
    try:
        print(review(phase))
    except maintenance.HoldError as error:
        print("Held.", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))

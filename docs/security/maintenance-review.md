# Maintenance review

[Maintenance review](../../.github/workflows/maintenance-review.yml) is an
optional, owner-dispatched advisory on public Workbench. Choose the current
main branch and a Dependabot pull request number. Leave advice off for a
deterministic evidence report. The result is always **hold for review**. A
successful job means the report was produced. Keep this job out of required
checks and never use its success to authorize a merge.

## Evidence

The runner loads the [review script](../../scripts/advisory.py) at the
dispatched main commit. GitHub access is read-only. No proposed code is
checked out, installed or executed. The script requires all of the following.

- One signed Dependabot commit from this repository, directly based on current
  main, on an open pull request ready for review.
- A one-step Biome patch bump in the root manifest and a bounded lockfile
  change. The script checks names, status and line counts. A malicious
  lockfile can satisfy those conditions.
- One completed first attempt by the known CI workflow. Five named checks
  must have succeeded, with only the optional repair job skipped. Each check
  must come from GitHub Actions in the matching suite on the reviewed head.
  Its URL must match the corresponding job in the first attempt of that exact run.
  Changed workflow IDs or check names require a review of this policy.

Partial evidence, a stale base, a changed head or a failed request stops the
run. The summary records the revision pair, run ID and rubric. Only the
recorded revisions are covered. Independently reconstruct the lockfile, check
transitive dependencies and install hooks, verify package origin and artifact
digests, review advisories and confirm release age before any decision.
A signed bot commit does not establish the safety of what it installs.

## Optional model advice

The ordinary Actions job makes at most one [structured API
request](https://developers.openai.com/api/docs/guides/structured-outputs)
with no tools or retries. This keeps the permission set small and avoids
additional agent runtime jobs. It sends the tool name, versions, lockfile
line count, verification limitations and fixed instructions. Pull request
prose, code, logs and comments stay out of model input. Only a predefined
manual review priority can appear in the report. The script checks CI and
both revisions again after inference. A stale response may still incur a charge.

Before opting in, restrict the GitHub environment named
`maintenance-review` to main. Set an environment-only
`MAINTENANCE_OPENAI_KEY` from a separate project with provider-side spending
controls. Never reuse a personal token or a repository-wide secret. A
workflow change on trusted main could disclose any secret it can access.
Review changes there independently. GitHub can create the empty environment
on first use. No deployment object is requested.

Advice defaults to off. Enabling it with no key fails closed. The pinned
[GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
request uses billed input tokens and up to 80 completion tokens. Each fresh
dispatch can incur a separate charge. [Standard hosted runner
minutes](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
are free on this public repository. The run and its summary are public.

## Automated development patch policy

[Development patch review](../../.github/workflows/patch-review.yml) is independent of the manual advisory. In its default shadow mode it starts after a successful first CI run on a local Dependabot biome-patch proposal. Dependabot groups only the Biome development dependency there so other tooling updates cannot contaminate the two-file proof. A version jump of more than one patch still requires separate review. GitHub uses trusted main for the workflow. Review, attestations, and publication never check out candidate code, consume build outputs or restore caches. The ordinary pull request CI process does execute proposed dependencies. Keep its credentials and network authority separate.

Only CI completions for `dependabot/npm_and_yarn/biome-patch-*` can start
the workflow. A skipped job supplies no evidence. A held review reports
the failed stage using fixed text and omits remote error messages.

The pilot checks the latest [main CI run](../../.github/workflows/ci.yml) on
the exact base commit before each stage, after each provider response and
again before the squash request. Each check reads the run and its job list
with the existing Actions permission. The run must come from a push, schedule
or manual dispatch. The first attempt must pass the quality gate, macOS
boundary test, dependency audit and secret scan. Only the two pull request
jobs may be skipped. A green retry, even of every job, holds automatic updates. Inspect the
first failure for a flaky test or a missing runner. Reproduce and fix a test
failure, then require a fresh full run on the current commit.

If the pilot holds for main CI, inspect the latest run before retrying.
Wait for a running check to finish. For a missing run, including after a
token-based merge, run the full CI workflow on main and verify the revision.
Resolve any failure before considering another update. This check stops
subsequent proposals until main has evidence. It does not start another
workflow or roll back a change.

The proof binds the pull request to a signed, single-parent GitHub bot commit against current main, an exact CI run and suite, the five required jobs and a skipped repair job. It checks the strict branch rule and rejects unknown labels, requested reviews, objections and discussion other than bounded owner rebase commands. Missing evidence stops the run.

Only a one-step development patch for Biome qualifies. All root entries must be identical except the two regular dependency files. The [verifier](../../scripts/biome_proof.py) reconstructs both files byte for byte. It verifies eleven registry digests against signed provenance, source repository, release workflow, transparency evidence, version, dependency graph, install metadata, minimum fourteen-day age and public npm advisories. Use official Node 26 with npm's bundled Sigstore verifier and isolated trust metadata. The proof expires after thirty minutes. The job never downloads or installs a proposed tarball. A trusted upstream build can still be compromised. An empty advisory result only covers published findings.

The proof and the optional publisher each check all eleven exact package versions against npm's bulk advisory endpoint and [GitHub's advisory database](https://docs.github.com/en/rest/security-advisories/global-advisories#list-global-security-advisories). Each stage makes one unauthenticated npm request and two GitHub requests. The default reviewed results exclude malware, so the second GitHub request asks specifically for malware. A match, missing response or invalid response holds the proposal. Only a fixed reason appears in the job log. After the final lookup the publisher checks the revision, CI, branch rules and proof expiry again.

### Operating modes

Keep MAINTENANCE_STAGE unset for shadow. Before enabling paid review, restrict the maintenance-review environment to main, verify repository and ruleset ownership, require the five GitHub Actions checks on current main, and confirm only the owner can bypass. Set separate MAINTENANCE_OPENAI_KEY and MAINTENANCE_GEMINI_KEY environment secrets. Configure exact returning model IDs with MAINTENANCE_OPENAI_MODEL and MAINTENANCE_GEMINI_MODEL. Verify each response shape on fictional data first. Use provider-side spending controls. Never reuse an interactive credential.

The review setting adds two independent, tool-free critiques of fixed evidence. The job checks both model IDs and both key formats before contacting either provider. Missing settings and swapped keys stop the pair. Format checks cannot detect revoked credentials or unavailable models. Each provider receives at most one request per run. A hold or an invalid response stops the run before any further calls. The summary names the provider and distinguishes a hold from an unavailable or invalid review without printing response text. Duplicate JSON fields invalidate evidence. The proof must still be current when the last review finishes. Models provide advisory concerns only. The proof, review results, strict branch rules and final revision check are all required. Any uncertainty stops the run. The merge setting enables a separate job with a short-lived repository contents token. It can request an exact-head squash. GitHub enforces branch freshness. A write token has broader powers than that request, so changes to trusted main remain sensitive. Do not grant bypass to the workflow. Neither model has that token.

### Reading a review

The public job summary lists elapsed milliseconds for each attempted model
request, including failures. The timer covers the request and response parsing.
It excludes verification, queue time and runner setup. If the first reviewer
holds the change, the second receives no request.

Input and output counts come from the
[Chat Completions usage fields](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/).
The script checks the model ID and accepts only positive integer counts up to
8,192 input tokens and 1,024 output tokens whose sum matches the reported total.
Missing or inconsistent counts show as unavailable. A timeout can still incur
a charge. Use the provider's billing records to check actual costs. The counts
have no effect on the review decision. No raw response, prompt, error message
or usage breakdown appears in the summary.

### Publication

The publisher sends one squash request. It then checks the closed pull request,
both [Git commits](https://docs.github.com/en/rest/git/commits#get-a-commit)
and the current main branch. Both commits must have the reviewed base as
their only parent and refer to the same complete file tree. The pull request,
merge receipt and main must agree on the resulting commit. If the connection
drops, the publisher can still confirm the result from the read-only checks.
It never retries the write. Missing or conflicting evidence after a write
reports an unconfirmed publication. Inspect the pull request and main before
taking action. This check can detect an unexpected result after a merge.
It cannot undo a merge or confirm downstream deployment.

### Verification after a squash

Only a verified squash can produce the commit ID for a separate job that
[starts CI on main](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event).
GitHub can suppress a push run after a token-based merge. An explicit
[workflow dispatch](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
also uses the existing full-history secret scan. Dispatch runs once and
requires a numeric run ID in the response. Its temporary Actions write
permission can affect other workflows. Keep this job free of checkouts,
third-party actions, credentials beyond its job token and PR inputs.
The publisher cannot dispatch workflows and the dispatcher cannot merge.

A read-only job uses the trusted pre-merge code to follow that run for
about twenty minutes. It checks the first attempt, the exact commit,
the latest main CI job list and the current main reference. A newer main
commit can win the race before dispatch. Its results cannot verify the
earlier change. Neither a failed check nor a missing response triggers a
second merge or an automatic revert.

If verification fails, inspect the merge receipt, main history and the
linked CI run. Keep publication disabled while resolving any uncertainty.
If the dispatch response was lost, check existing runs before starting
another. If the change caused a regression, prepare a reviewed revert
through the protected branch.

Disable the workflow and cancel pending jobs before emergency revocation. Switching the variable alone may leave an already queued run active. Check GitHub for the actual merge outcome before taking further action. Token pushes can suppress push workflows. Check main independently and explicitly verify downstream delivery for any future publisher. Security fixes, runtime, workflow, permission, feature changes and broad code repairs are outside this merge policy. Do not relax evidence to clear a backlog.

See [workflow_run isolation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run), [merge semantics](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request) and [workflow trigger behavior](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).

## Ruff lockfile review

[Ruff patch evidence](../../.github/workflows/ruff-review.yml) runs on trusted
main after successful first-attempt CI for a separate Dependabot Ruff patch.
Routine uv proposals wait 14 days. Security updates follow their own schedule.
The job checks the signed commit, both complete root trees and all five
required checks. It reads proposed files as data and never installs them.

The [verifier](../../scripts/ruff_proof.py) reconstructs the next patch from
[PyPI release metadata](https://docs.pypi.org/api/json/#get-a-release).
Every file must be at least 14 days old. The wheel targets must match the
previous release, allowing reordered platform tags within a filename.
Each proposed filename, URL, hash, size and timestamp must match the
reconstruction exactly. A reported vulnerability, yanked file, manifest
change, skipped version or changed revision holds the proposal.

After the PyPI checks, the job looks up the exact Ruff version in GitHub’s
advisory database. It checks reviewed vulnerabilities and malware separately.
A match or unavailable evidence holds the proposal. The job rechecks both
revisions and the CI run after these lookups.

Read the Actions summary for the evidence or the step that held it.
A match leaves publisher identity and the safety of the binaries unresolved.
The job has read-only permissions, no model keys and no merge step.

### Reusing the evidence check for a nested CLI

The read-only runner also recognizes the public Dotfiles repository by
its numeric GitHub ID. A separate workflow there must pin the trusted
Workbench scripts to a reviewed commit. This code alone does not enable it.
The workflow needs read access to contents, checks, actions and pull requests.
Use the repository's CI workflow ID and a dedicated Ruff patch group under
the CLI directory. Never execute files from the proposed revision.

Dotfiles has three CI jobs named lint, cli and gitleaks. The verifier checks
their exact first attempt and confirms the pull request still points at the
tested revisions. Incomplete associations hold the proposal. It compares
the full root trees before descending into the CLI directory. Only the Ruff
lock entry may change, with one optional exception for a development minimum
in the same minor series. The minimum in the manifest and its matching
lockfile requirement must both advance to the exact next resolved patch.
The report identifies that change. After checking both lines independently,
the verifier reconstructs the remaining bytes from release metadata.

The Workbench policy still requires its own five checks and an unchanged
manifest. Ruff checks have no paid reviewers or write permissions.

### Other private projects

A private project's trusted main workflow can pin these four scripts and
set `RUFF_PROJECT` to a literal JSON object. For example, a fictional
project with two checks could use this configuration.

```json
{"repository":1,"workflow":42,"directory":"src","jobs":["Static analysis","Unit tests"]}
```

Use the numeric repository and CI workflow IDs, the complete list of successful
job names and one directory name, or an empty string for the repository root.
Do not derive this configuration from event payloads, PRs or workflow inputs.
The verifier confirms the private repository identity with GitHub. It requires
the workflow at `.github/workflows/checks.yml` and an isolated
`ruff-patch` group. Only the lockfile may change. The two public policies
reject overrides. All credentials stay with the GitHub API. PyPI receives
only a public Ruff version query.

Run the read-only job after the first successful PR run from Dependabot.
Bind the event to the expected repository, workflow, branch prefix and bot.
Check out only the trusted verifier files at an immutable revision without
persisting credentials. Never fetch a PR checkout, cache or artifact in
that job. Validate new pins and policy changes independently before enabling.

### Private Biome reports with a separate build

The read-only entry point `scripts/biome_review.py` checks a private project's
CI jobs and one build from a different GitHub App. Pin the script together
with `advisory.py`, `maintenance.py` and `biome_proof.py`. Use the same trusted
checkout and official Node runtime as the existing signed package check.
Set `BIOME_PROJECT` in the trusted workflow using fixed values. A fictional
project could use the following configuration.

```json
{
  "repository": 1, "workflow": 42, "jobs": ["Unit tests", "Browser tests"],
  "build": {"id": 12345, "slug": "preview-build", "name": "Build preview"}
}
```

The expected CI file is `.github/workflows/ci.yml`. Use a single root
`biome-patch` development group. Keep proposed files out of the review job.
The check verifies the complete Git tree, exactly two modified files, the
next patch version, every platform package and the publisher signatures.
The separate build must point to the same pull request, repository, base
and head. A pending build, additional check or replacement build during
review holds the update. Recheck the current main revision before acting
on a report. This entry point has no model requests, publication step or
merge authority.

### Optional independent review for the private Biome check

The default command still reports evidence without a model. A repository can
opt into two read-only reviews after validating its workflow and authorizing
provider costs. The review has no merge or deployment step. Keep the same
immutable verifier revision, trusted project configuration and PR and CI
identifiers in both jobs. Use fresh runners, no shared caches or artifacts,
and keep the existing read-only permissions.

1. In the evidence job set `BIOME_REVIEW_STAGE` to `review` and run
   `scripts/biome_review.py prove` without provider keys. Expose the step
   outputs `head`, `issued`, `previous` and `receipt` as job outputs.
2. Only after that job succeeds, run `scripts/biome_review.py critique`
   in the same workflow run on the first attempt. Set the same stage and
   pass those four outputs through `VERIFIED_HEAD`, `PROOF_TIME`,
   `BIOME_PREVIOUS` and `BIOME_RECEIPT`, respectively. Supply both model
   IDs and dedicated keys only to this step from a main-only environment.
   Never source these inputs from a pull request, manual input or comment.
3. A hold, a changed build, a retry or an expired receipt stops the review.
   Investigate the evidence before acting. A successful review leaves the
   pull request open.

The receipt binds the exact policy, workflow run, PR, revisions, CI, separate
build check, start time and review facts. Its integrity depends on trusted
GitHub job outputs. It detects mixed results but cannot authenticate an
untrusted workflow. The review job checks GitHub metadata without fetching
proposed files. Each provider receives only the public tool and version pair,
the number of checks and fixed verification facts. It receives no repository
identity, PR text, deployment link, source, credential for another provider or
other reviewer's verdict. A model can flag uncertainty in those facts. It
cannot determine that the package itself is free of malicious behavior.

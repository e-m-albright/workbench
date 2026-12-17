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

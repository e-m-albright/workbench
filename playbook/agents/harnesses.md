# Agent Harness Landscape — Watch

**Status:** OPEN / ongoing survey. Not an active build — a tracked view of the
coding-agent tooling landscape and where our own harness ambitions sit.

**Last surveyed:** 2026-09-15 · **Next review cue:** when a tracked tool ships a
step-change, or roughly quarterly.

**Project this belongs to:** *own our coding surface.* The install-manifest side
of this watch lives in [`config/packages.toml`](https://github.com/e-m-albright/dotfiles/blob/main/config/packages.toml) (the
`AI CLI Tools` / `IDE` sections). This doc is the reasoning and capability view.

---

## The bet

The long-term aim is to **own the coding harness** — the layer between us and the
model — rather than rent it. Owning it buys transparency (nothing injected behind
your back), stability (your workflow doesn't break when a vendor reshapes their
prompts), and eventually **privacy/control** by pairing a self-owned harness with
a self-hosted open model. That last part is a different problem for a different
day (see [local-llm-stack.md](https://github.com/e-m-albright/dotfiles/blob/main/docs/local-llm-stack.md)) — the fantasy endpoint is
wiring a minimal harness like Pi to a Kimi K2/K3-class open model we control.

This is explicitly **not** a bet on agent velocity for its own sake.

## Selection and current configuration

This page compares harness designs and preserves dated vendor evidence. Workbench's
current agent roles live in [its agent documentation](../../docs/agents/README.md),
Pi behavior in [the capability inventory](../../docs/agents/pi/README.md), and
containment in [the isolation contract](../../docs/security/isolation.md).
Historical upstream capability matrices below do not describe Workbench's wrapper.

### Guiding principles

- **Velocity is gated by human comprehension, not agent count.** Spinning up more
  concurrent agents doesn't raise real throughput once you can't hold what they're
  doing in your head — it lowers it. More running things makes comprehension
  worse, not better.
- **Maintenance tax is the true cost of owning the bleeding edge.** A self-owned
  harness means every brilliant idea that lands in some other tool becomes work to
  port or forgo.
- **Distance from the frontier is a feature, not a bug.** A harness that
  intentionally separates you from the week-to-week churn is doing you a favor.
  Pi's minimalism is this stance made concrete.
- **Prefer the smallest thing that holds.** Higher-level abstractions that hide
  the agent loop (agent inboxes, orchestrators) are off the table while they hide
  more than they reveal.

### Evidence update: minimum viable harness

Recent sources point in the same direction without proving one universal recipe:

- OpenAI's greenfield software-factory case study credits repository legibility, short map-like instructions, executable architecture constraints, isolated environments, and direct access to tests, logs, traces, and the UI. Its million-line, first-party internal experiment is evidence that those conditions can support high autonomy, not that an established personal codebase should copy the factory or relax merge boundaries.
- Anthropic reports removing more than 80% of Claude Code's system prompt for newer models without measurable loss on its own evaluations. The transferable practice is to delete duplicated guidance, prefer expressive interfaces, and progressively disclose specialized workflows. Safety policy remains explicit and enforced.
- Hugo Bowne-Anderson frames harness scope through action complexity and context complexity. Add memory, compaction, subagents, or hooks only when a real task occupies the part of that matrix that needs them, then reconsider the machinery as models improve.
- A 2026 study of 2,853 public repositories found context files were usually the only adopted configuration mechanism, with `AGENTS.md` emerging as the cross-tool convention. This is an adoption baseline, not evidence that advanced mechanisms never help.
- METR's February 2026 update says current developer uplift is likely better than its early-2025 slowdown result, but selection effects prevent a reliable estimate. Its separate transcript analysis finds high time savings on selected Claude Code tasks, especially with concurrency, while explicitly treating those numbers as soft upper bounds on productivity.

The decision rule remains: start from repository context, native tools, deterministic gates, and one observable execution loop. Add a harness feature only for a named recurring failure with a removal path and measurable verification. Do not use vendor throughput as a proxy for owner value or maintainability.

Sources: OpenAI, [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering/); Anthropic, [The new rules of context engineering for Claude 5 generation models](https://claude.com/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models); O'Reilly, [Stop Overengineering Your Agent Harness](https://www.oreilly.com/radar/stop-overengineering-your-agent-harness/); Galster et al., [Harness Engineering for Agentic AI Coding Tools](https://arxiv.org/abs/2602.14690); METR, [developer productivity experiment update](https://metr.org/blog/2026-02-24-uplift-update/) and [transcript-analysis note](https://metr.org/notes/2026-02-17-exploratory-transcript-analysis-for-estimating-time-savings-from-coding-agents/).

### Factory: optimize the loop before replacing the harness

Reviewed 2026-11-17. Factory's [Droid 1.0: Building a Frontier Harness](https://factory.com/news/frontier-harness), 2026-10-29, describes a shipped model-independent harness, desktop/terminal clients, a shared session daemon, and a Node SDK using that same runtime. Its direction is an enterprise execution product plus an internal agent-assisted optimization process, not merely a better coding prompt.

The strongest reusable mechanisms are programmatic tool calls in a JavaScript sandbox with no independent filesystem or network access; bounded printed results with searchable full logs; on-demand tools; append-only request construction; completion notifications instead of polling; bounded retry and repetition detection; and removing repeated startup and per-turn work. Engineers review proposed harness changes after controlled evaluations across affected model families. The [efficiency guide](models/efficiency.md#factory-measurements-and-their-limits) owns the numbers and benchmark caveats.

**Useful here:** improve existing tool composition, result selection, cache observability, and verified recovery only when traces reveal a bottleneck. A program may combine independent reads and deterministic checks, but must return to the operator at authorization and uncertain-outcome boundaries. **Foolhardy:** rebuild Factory's self-optimizing platform, shared daemon, router, or fleet for one operator; assume a model-independent harness makes every optimization model-independent; or run hundreds of writes because the scripting interface makes it possible. Compare Droid only for a recurring capability gap that the supported harnesses cannot close more simply.

### Ramp: sessions are not execution environments

The New Stack's [Ramp built an AI agent harness in six weeks — and LangChain's CEO says it's part of a bigger shift](https://thenewstack.io/ramp-laminar-agent-harness/), 2026-10-22, reports that Ramp's internal Laminar separates persistent session history and orchestration from disposable execution sandboxes, supports asynchronous work and approvals, and centralizes credentials and tool access in a Connectors Service. This is an operating architecture reported by Ramp and summarized by a publisher whose owner invests in LangChain, not a public component independently evaluated here.

The separation is useful: preserve task state when a worker disappears, keep reusable credentials outside generated-code execution, and let long jobs finish without spending model calls polling. It does not establish that building a new harness is cheaper. Six weeks to a first version excludes ongoing security, incident response, migrations, compatibility, and support. Reuse existing runtimes and application-owned state first; build shared infrastructure only when several real workflows need the same missing primitive. The [integration guide](integrations.md#company-harnesses-and-the-gateway-ownership-question) separates Laminar from the unrelated Runlayer dispute.

### Retest old practices without deleting safety boundaries

In [Rethinking Claude Code Best Practices — Lydia Hallie, Anthropic](https://www.youtube.com/watch?v=vlfCjWuv4es), AI Engineer, 2026-11-11, Hallie argues for removing obsolete steering instructions, moving repeatable verification into hooks and CI, and separating disposable execution environments from durable effects. The transcript's 5:30–10:47 discussion explicitly distinguishes model approval, tool rules, and operating-system containment; 10:53–15:10 covers verification checkpoints and risk-tiered review. These reinforce the current boundary, not permission to discard policies because newer models understand intent better. Keep non-obvious repository invariants, source-release rules, and consequential-action authorization explicit. A cloud sandbox does not undo a sent message or published commit.

[Claude Mods Is The Biggest Claude Code Upgrade Since Skills](https://www.youtube.com/watch?v=Rn4nmFRPe0s), Chase AI, 2026-10-02, demonstrates UI/event customizations and a cache-status display. Its transcript is grounded, but the attempted official `/docs/en/mods` page returned 404; the exact supported API and permissions were not verified. Treat this as a customization lead, not an install recommendation or proof that a hook safely intercepts every execution path. Avoid its suggestion of broadly auditing past sessions without a bounded, approved source scope. Use native features before adding another plugin with session-wide authority.

### Local harness versus hosted agent service

A CNCF commentary summarized the case for separating a scalable agent loop from the filesystems, sandboxes, permissions, context, and client interfaces around it. That is a sensible architecture for hundreds of migratable sessions, but it does not make a cloud-native control plane a requirement for a single operator. Kubernetes' Koordinator GPU-utilization case in the same article is unrelated evidence about workload scheduling, not evidence for agent-harness design.

Keep Pi local and inspectable while one machine and one parent plus bounded worker meet the need. Revisit a hosted split only when measured session recovery, multi-device continuity, shared execution capacity, or tenant isolation cannot be solved by Paseo, hosted vendor tasks, or the current worker. At that point define the agent loop, execution environment, storage, identity, policy, and client protocol as separate contracts before selecting Kubernetes or another substrate.

Source: The New Stack, [What Kubernetes' “monolith” lesson means for AI agent harnesses](https://thenewstack.io/kubecon-agent-harness-koordinator/), 2026-10-02. The article is HPE-sponsored and mainly summarizes Craig McLuckie's argument rather than presenting an implementation evaluation.

### Executable world models for long-horizon work

[Schema](https://schema-harness.github.io/) adds a sharper pattern for agents that must discover an environment and act over many steps: preserve observations as an append-only ground-truth history; compile the current hypothesis into an executable state-transition model; replay that model against all prior evidence; search and plan cheaply inside the model; use real actions mainly to learn or commit; and invalidate the remaining plan as soon as reality disagrees. The model is useful because it is readable, diffable, replayable, and falsifiable, not because it is a perfect simulation.

The business-process translation is concrete. Long-running automation needs observable case state, typed transitions, explicit invariants, checkpointed progress, idempotent side effects, deterministic verifiers, and a surprise-triggered stop-and-replan path. Consequential writes still cross a policy or human-approval boundary. The objective is not an agent that keeps talking for hours. It is a workflow that can prove which state it believed, why a transition was legal, what changed in reality, and whether the promised outcome occurred.

This also sharpens evaluation: report the model, harness, tools, context policy, stopping rule, and test-time token or dollar budget together. Schema's roughly 99% ARC-AGI-3 result is self-reported on the Public set, uses a fixed fallback that retains the stronger per-game result from two model runs, and makes no held-out or Semi-private performance claim. Treat the score as evidence that the benchmark is harness-sensitive, not as independent proof of general long-horizon reliability.

**Disposition:** adopt the executable-world-model loop as a design criterion, not Schema itself as a dependency. A new long-running automation should identify its event history, state model, transition checks, verifier, mismatch response, and write authority before receiving more autonomy.

Source: Impossible Research, [Schema](https://schema-harness.github.io/), 2026.

---

## How to read the landscape — tiers

Tools are grouped by **how much they hide** — which is the axis that matters for
the "own your surface" goal.

| Tier | What it is | Hides | Our posture |
|---|---|---|---|
| **1 — Terminal harness** | Agent loop in your terminal; you see every tool call | Least | Candidates for a self-owned surface |
| **2 — Editor-integrated** | Agent embedded in an IDE/editor | Some (editor + cloud) | Useful, but not "ours" |
| **3 — Orchestration / inbox** | Manages fleets of agents, worktrees, or an "agent inbox" | Most | Deliberately avoided for now |

---

## Products around the coding loop

A focused review on November 27, 2026 found several vendors expanding beyond implementation. These are documented product directions, not independently measured productivity gains or approved installations.

| Product | Documented direction | Boundary to evaluate |
| --- | --- | --- |
| [Cursor Projects](https://cursor.com/blog/projects-multiplayer), November 10 | Multiplayer beta with shared requirements, memory, task visibility, and cross-teammate agent coordination | Context ownership, conflicting decisions, revocation, and export; a shared board does not prove better coordination. |
| [Cursor live apps](https://cursor.com/changelog/build-live-apps), November 5 | Application creation plus hosting, optional Postgres, sign-in, and sharing | Database and hosting portability, secrets ownership, security review, and explicit publication. Compare against internal-tool infrastructure, not just editors. |
| [Security Factory](https://factory.com/news/security-factory), November 10 | Private preview connecting security signals, exploitability investigation, and tested remediation | Reproduce the finding and verify the fix and regressions; do not infer value from scanner severity or patch volume. This is Factory's product, not Mastra Factory. |
| [Devin Bots](https://devin.ai/blog/introducing-devin-bots), November 17 | Continuing responsibilities with memory, permissions, child sessions, and a decision inbox | Define success, spend limits, accessible systems, approval points, and a legitimate no-op before delegating ongoing responsibility. |
| [Claude Ship](https://claude.com/product/claude-ship) | Separate Code Review, PR Steward, and policy-based Approvals for GitHub | Start with capped review and manual remediation; observe-mode approvals can still incur review and classifier charges. The product currently excludes Zero Data Retention, HIPAA configuration, and customer-managed encryption-key organizations. |

Revisit these products when coordination, remediation, review, or internal-app operations is a measured bottleneck. Do not replace an inspectable local loop merely to acquire a fleet. Keep code execution, approval, merging, and deployment as separate grants. [Pax and Harness](frameworks.md#pax-and-the-harness-beta) owns the Python application alternative.

## Catalog

Everything on the watch list, grouped by tier. The deep-profiled comparison set
(Tier 1, seven tools) has a full capability matrix below; the additions are
catalogued at the positioning level and flagged for later deep-profiling.

### Tier 1 — terminal harnesses

| Tool | Lineage | License | Positioning / why it's here |
|---|---|---|---|
| **Pi** | Mario Zechner → earendil-works | MIT | The minimal, transparent, self-extensible core. Our primary "own it" candidate. Sub-1k-token prompt, 4 tools, deep extension API, 3-ecosystem subscription auth. |
| **Oh My Pi** (`omp`) | can1357 fork of Pi | MIT | Batteries-included Rust reimplementation. Already builds most of what base Pi omits (LSP, DAP, subagents, hash-anchored edits) and *inherits* existing `.claude`/`.codex` configs. The "already assembled" version of the Pi bet. |
| **Claude Code** | Anthropic | proprietary | Terminal coding agent. Subscription (Claude Pro/Max). Mature, deep hooks/skills/subagents/sandbox. |
| **Codex** | OpenAI | Apache-2.0 | Terminal coding agent. ChatGPT-subscription auth. Real OS sandboxing, V4A `apply_patch`, MCP client *and* server, cloud/async. |
| **Open Interpreter** | Codex fork (Open Interpreter) | Apache-2.0 | Relaunched in July 2026 as a Rust coding agent for low-cost/open models; the original Python computer-use project moved to a community fork. Emulates provider-recommended harnesses (Kimi Code, Qwen Code, DeepSeek TUI, Claude Code, SWE-agent), retains Codex sandbox/MCP/approval foundations, and speaks Codex exec + ACP. Direct Pi competitor at the CLI layer, but differentiated around harness emulation rather than a tiny self-owned core. Very popular and a strong tool to try later; no need to evaluate it today. *Deep-profile pending.* |
| **Amp** | Sourcegraph | proprietary | Frontier-pushing, heavily built-out. Mode-dial instead of model choice; Orbs remote agents; Oracle/Librarian sub-agents. Watch, not adopt. |
| **Droid** | Factory.ai | proprietary | Frontier-pushing. Model-routing philosophy, Missions orchestration, broadest surface (CLI/IDE/Web/Slack/Linear/Jira). Top Terminal-Bench claims. Watch, not adopt. |
| **OpenCode** | sst (Anomaly) | MIT | Vendor-neutral, 75+ providers, client/server + SDK, ACP everywhere, reads `CLAUDE.md`. The open-source neutral option. |
| **Aider** | Paul Gauthier | Apache-2.0 | The OG minimal git-native terminal pair-programmer. BYOK, repo-map, commit-per-change, maintains the Polyglot leaderboard we already cite. Closest philosophical cousin to Pi's minimalism. *Deep-profile pending.* |
| **Gemini CLI** | Google | Apache-2.0 | Open-source terminal agent, generous free tier on Gemini. **Largely superseded by Antigravity** (Google's agentic IDE) — tracking mainly for the local-model/free-tier angle. *Deep-profile pending.* |

### Tier 2 — editor-integrated agents

| Tool | License | Positioning |
|---|---|---|
| **Cursor** | proprietary | AI-native VS Code fork (Anysphere). Subscription. Strong inline + agent modes; increasingly pushing **cloud/background agents** (drifts toward Tier 3). Previously evaluated and tombstoned in our manifest. |
| **Cline** | open source | Autonomous coding agent as a VS Code extension. BYOK, MCP-heavy, plan/act split. Notable as an open, editor-embedded option. *Not host software — lives in the editor, so catalogued here, not in the manifest.* |
| **Antigravity** (IDE) | proprietary | Google's agentic IDE; the successor surface to Gemini CLI. Introduces **agent-inbox / agent-manager** UX — see Tier 3 note. The IDE remains tombstoned in the host manifest. The separate `agy` terminal CLI was re-enabled on 2026-10-25 with [Workbench rules and skills management](../../docs/agents/antigravity.md). |

### Tier 3 — orchestration / multiplexers / agent inboxes

Evaluate these tools on whether they make pending decisions, evidence and
interruptions easier to manage. Concurrency alone does not justify adoption.

| Tool | Positioning | Our take |
|---|---|---|
| [Conductor](https://www.conductor.build/docs) | Parallel coding agents and worktrees | Deferred. Reconsider when parallel changes need coordinated review. Check local and cloud execution separately. |
| [cmux Classic](https://cmux.com/classic) | Terminal and browser panes | [Retired](../../docs/decisions/tombstones.md). Evaluate [NEXT](https://cmux.com/next/docs) separately. [Chief](https://cmux.com/next/docs/home-and-chief) is its conversational coordinator. Support for external coding agents alone cannot establish which provider sees Chief conversations. |
| **Cursor agents** | Cursor's cloud/background agent surface | Heavy; hides execution. Not our direction. |
| [Antigravity App](https://antigravity.google/download/) | Desktop agent manager, separate from the IDE and CLI | Evaluate the [automation dashboard](https://antigravity.google/docs/commands/automation/) for recurring reviews. Keep the managed CLI boundary for work that requires isolation. |
| **[Isomux](https://isomux.com/)** | Visual agent office for coordinating sessions, state, and handoffs | Useful inspiration for one operator doorway, glanceable working/ready/blocked state, and concise evidence handoffs. Patterns mined; do not adopt another permanent orchestration layer unless measured friction creates a concrete need. |

---

## Historical capability snapshot — deep-profiled set (2026-07-20)

This table is retained as a dated research snapshot, not a maintained parity
matrix. Current decisions live above and in `docs/agents/pi/decisions.md`; the
cross-vendor matrix format was retired because fast vendor churn made it drift.

Legend: **●** native / first-class · **◐** partial / limited / via-IDE ·
**◈** only by building or installing an extension · **○** absent (by design or unbuilt).

A richer, theme-aware visual version of this matrix was generated as a companion
report; this table is the durable source of truth.

| Capability | Pi | Oh My Pi | Claude Code | Codex | Amp | Droid | OpenCode |
|---|---|---|---|---|---|---|---|
| **License** | MIT | MIT | proprietary | Apache-2.0 | proprietary | proprietary | MIT |
| **Implementation** | TS/Node | Rust+TS | TS/Node | Rust | TS/Node | proprietary | TS/Bun |
| **BYOK breadth** | ● 20+ | ● 40+ | ◐ Anthropic-centric | ◐ OpenAI+local | ○ none | ● multi+custom | ● 75+ |
| **Subscription auth** | ● Claude+ChatGPT+Copilot | ● Anthropic/Gemini/Copilot | ● Claude Pro/Max | ● ChatGPT | ◐ ChatGPT link | ○ own plan | ○ BYOK only |
| **Per-role model routing** | ◐ | ● 5 roles | ◐ | ● per-subagent | ● mode | ● complexity | ◐ |
| **Edit primitive** | string | hash-anchored | string | V4A apply_patch | string | Edit/ApplyPatch | string+apply_patch |
| **Stale-edit safety** | ◐ read-first | ● reject-on-drift | ◐ read-first | ◐ context-anchor | ◐ | ◐ | ◐ |
| **Background shell** | ○ (tmux) | ● | ● | ● | ◐ | ◐ | ● |
| **AGENTS.md / CLAUDE.md** | ● | ● reads 8 fmts | ● | ● | ● +globs | ● | ● +CLAUDE fallback |
| **Auto-compaction** | ● | ● | ● | ● | ◐ | ◐ | ● |
| **Cross-session memory** | ○ DIY | ● retain/recall | ◐ | ◐ | ◐ | ◐ | ○ |
| **Built-in subagents** | ○ tmux/ext | ● task+smol | ● Agent+types | ● worker/explorer | ● auto | ● custom droids | ● explore/scout |
| **Multi-agent orchestration** | ◈ ext | ● swarm DAG | ● Workflow | ● threads+CSV | ◐ Orbs | ● Missions | ◐ task |
| **Parallel worktree isolation** | ○ | ● COW | ● worktree | ◐ | ◐ | ● | ◐ |
| **Background / async tasks** | ○ | ● | ● | ● +cloud | ● Orbs | ● Computers | ◐ Actions |
| **Plugins / custom tools** | ● deep | ● | ● +MCP | ● | ● | ● | ● |
| **Lifecycle hooks** | ● 30+ | ◐ stream-rules | ● | ● | ◐ 5 | ● | ● |
| **Skills (SKILL.md)** | ● | ● +8 fmts | ● originated | ● | ● | ● | ● +.claude |
| **MCP client** | ◈ build ext | ● +inherits cfg | ● | ● | ● | ● | ● |
| **MCP server (expose self)** | ○ | ◐ | ◐ serve | ● mcp-server | ○ | ○ | ○ |
| **Approval / permission modes** | ○ DIY | ● prompt+remember | ● modes+rules | ● policies | ◐ off-default | ● autonomy | ● allow/ask/deny |
| **OS-level sandbox** | ○ | ◐ COW (not syscall) | ● Seatbelt | ● Seatbelt/bwrap | ○ | ◐ | ○ |
| **LSP integration** | ○ | ● 14 ops | ◐ via IDE | ○ | ○ | ○ | ◐ 28 servers |
| **Semantic rename** | ○ | ● | ○ | ○ | ○ | ○ | ◐ |
| **DAP live debugging** | ○ | ● 28 ops | ○ | ○ | ○ | ○ | ○ |
| **Browser / computer use** | ○ | ● CDP+Electron | ◈ via MCP | ● computer use | ◐ screenshot | ○ | ○ |
| **IDE plugins** | ○ RPC only | ◐ Zed/ACP | ● VS Code+JB | ● VS Code+JB+Xcode | ● 4 editors | ● VS Code+JB | ● VS Code+ACP |
| **ACP (editor protocol)** | ◐ | ● Zed | ◐ Zed | ○ | ● Zed | ○ | ● Zed/JB/Nvim |
| **Cloud / async agents** | ○ | ○ ssh only | ● web+Actions | ● Codex cloud | ● Orbs | ● Computers | ◐ Actions |
| **GitHub PR review bot** | ○ gist | ◐ pr:// | ● @claude | ● @codex review | ◐ push-branch | ● @droid | ● /oc |
| **Git / PR workflow** | ○ gist | ● commit-split | ● | ● | ● push-branch | ● | ● /undo(git) |
| **Cost / token tracking** | ● footer | ◐ | ● /cost | ● /usage | ● usage | ● dash | ● stats |
| **Telemetry (OTel)** | ◐ install-ping | ◐ fork | ● | ● opt-in | ◐ | ◐ | ◐ local |
| **Session branch / undo** | ● tree/fork | ● checkpoint/rewind | ● resume/rewind | ● resume/fork | ◐ | ◐ fork | ● undo/redo |
| **Config format** | JSON `.pi/` | YAML `~/.omp/` | JSON settings | TOML config | JSON settings | JSON `.factory/` | JSON opencode |

### Open Interpreter vs Pi — overlap, but a different bet

The current Open Interpreter is a direct competitor to Pi in the broad sense:
both are open-source terminal coding-agent harnesses that can run across model
providers. It is not simply “another Pi,” though:

- **Pi minimizes and exposes the harness.** Its value is a very small core, broad
  provider/subscription support, and a deep extension surface we can understand
  and own.
- **Open Interpreter emulates model-specific harnesses.** It is a July 2026 Rust
  fork of Codex that switches among Kimi Code, Qwen Code, DeepSeek TUI, Claude
  Code, SWE-agent, and other prompt/tool conventions. Its value proposition is
  getting cheap/open models closer to the environment they were trained for,
  while retaining Codex-derived sandboxing, MCP, approvals, hooks, skills, ACP,
  and Codex SDK compatibility.
- **For our current setup, it is mostly redundant.** Pi is the transparent daily
  trial, and Codex already supplies the mature sandboxed path. Open Interpreter
  becomes useful if provider-specific harness emulation materially improves an
  open/low-cost model, or if a drop-in self-hosted Codex-compatible agent is
  needed.

**Traction snapshot (2026-07-25):** the repository has about 67.3k GitHub stars
and 5.8k forks, versus about 77.5k stars and 9.5k forks for `badlogic/pi-mono`.
Open Interpreter is therefore a very popular, highly visible project, though not
currently more starred than Pi. Its headline count is partly inherited from the
2023–24 Python project, so it does not measure adoption of the new Rust agent by
itself. The relaunch is active but young: ten Rust releases landed from July
14–18, the latest release assets have roughly 7.2k downloads, and recent merged
work is heavily maintainer-led. It looks like a strong tool to try later, after
the current product has had time to mature.

**Watch trigger:** no action today. Revisit after the Rust product has had a
quarter to stabilize, or sooner if open-model testing shows a material
harness-dependent quality gain.

### Pi vs Oh My Pi — the pair worth knowing

Same thesis ("the model is the moat, the harness is the bridge"), opposite
defaults:

- **Base Pi** — a tiny transparent core you own and build on. Standout perk:
  three-ecosystem subscription auth (Claude Max + ChatGPT + Copilot) in one tool,
  plus 20+ BYOK and local `llama.cpp`. Cost: a rebuild tax for anything beyond
  read/write/edit/bash.
- **Oh My Pi** — a ~55k-LOC Rust fork (single maintainer, young) that has already
  built the rebuild list and **inherits your existing `.claude`/`.codex`/`AGENTS.md`/MCP
  config** natively. The "already assembled" path.

**Key realization:** the "what must I rebuild?" question is really a *base-Pi*
question. Pick Oh My Pi and most of it evaporates — but you take on a large
opinionated fork instead of a small core you own.

### Pi UI surface experiments

- **Native fullscreen mode** provides transcript search, scrolling, selection, links, and prompt navigation. Workbench's current choice and the retired custom reader are documented in [Pi decisions](../../docs/agents/pi/decisions.md).
- **[@firstpick/pi-package-webui](https://pi.dev/packages/@firstpick/pi-package-webui)**
  — **interesting, but don't migrate now.** Third-party, MIT-licensed local
  browser companion by Firstp1ck. It runs Pi through RPC and adds multi-tab
  sessions, streaming output, model controls, uploads, workspace/Git views,
  extension widgets, notifications, and PIN-gated network access. Its real wins
  are multi-session management and remote access; the terminal footer now covers
  the information-density advantages. Revisit only if those two needs become
  real, and audit the package first because Pi packages execute with full user
  privileges.
- **[pi-gui](https://github.com/minghinmatthewlam/pi-gui)** — okay-ish looking,
  but not compelling enough yet; the visual direction does not inspire an
  immediate switch. It is **not an official Earendil/Pi app**: it is an
  MIT-licensed open-source Electron client by independent developer Matthew Lam
  (`minghinmatthewlam`). It wraps the official `@earendil-works/pi-coding-agent`
  runtime and keeps Pi session files as its source of truth, but lives in the
  developer's own repository and release channel.
- **[Open WebUI Computer](https://github.com/open-webui/computer) (`cptr`)** —
  **evaluated on mobile (2026-07-25), iceboxed.** Source-available (Open Use
  License) FastAPI/SvelteKit app that drives Pi/Claude Code/Codex alongside a
  terminal, a computer-use browser, filesystem tools, and chat — self-hosted over
  Tailscale. It is genuinely capable and the direction is appealing, but it
  didn't address a pain point we actually have, and the mobile experience (chat
  reliability and the low-contrast, hard-to-read interface) wasn't there for us;
  making it feel good would take meaningful custom-CSS/theming work, since it
  ships no high-contrast option. Paseo covers our daily phone-driving need far
  more pleasantly, so cptr is parked, not adopted. Worth another look if its
  mobile UI matures or we grow into its browser/computer-use capabilities. Fully
  removed from `dfs remote`; if a nicer-looking alternative is wanted later,
  [CloudCLI (siteboon/claudecodeui)](https://github.com/siteboon/claudecodeui)
  is the candidate to trial.

A listing in the pi.dev package gallery means a package is discoverable in Pi's
community ecosystem, not that Earendil authors or endorses it.

### Capabilities to verify before switching harnesses

Compare execution isolation, approval policy, provider authentication, context
handling, delegated work, tools, browser access, editor integration, and recovery
against the actual tasks. Verify each in the intended environment. Upstream Pi's
minimal core and Workbench's configured launcher have different responsibilities;
use the operational contracts above for the implemented configuration.

## Open-model inference

The model, runtime, router, managed-host, and serverless-GPU landscape now lives in
[open-model-inference.md](models/inference.md). This page owns agent harnesses;
it should refer to that comparison rather than preserving another volatile provider
or model ranking.

## Open questions / to-do (tracked)

- [ ] **Cross-harness mobile control:** Paseo over Tailscale is adopted. Do not build a replacement until Paseo fails a concrete workflow and an existing cross-harness client cannot satisfy it. A Pi-only browser UI cannot meet the requirement.
- [ ] **Deep-profile the additions** to matrix parity: Open Interpreter, Aider,
      Gemini CLI, Cline, Cursor (agent surface), plus Conductor/cmux positioning
      detail.
- [ ] **Local + open model path:** Compare models using the complete task, tool-loop quality,
      and privacy boundary. Read the current inference decision before another trial; see [open-model-inference.md](models/inference.md).
- [ ] **Re-verify churny facts** before any decision: model IDs (Amp/Codex change
      weekly), Oh My Pi LOC/stars, "Amp subagent messaging", Pi subagent "parallel
      mode". All flagged as fast-moving.
- [ ] **Revisit the "own the harness" build** when the maintenance tax visibly
      drops (Oh My Pi stabilizes) or a genuine step-change lands. Not before.
- [ ] **Trigger to re-open the decision:** subscription economics change, a
      privacy requirement appears, or Codex/Claude Code degrade.

## Sources (primary, 2026-07)

- Pi — [badlogic/pi-mono](https://github.com/badlogic/pi-mono),
  [design blog](https://mariozechner.at/posts/2025-11-30-pi-coding-agent/), pi.dev
- Oh My Pi — [can1357/oh-my-pi](https://github.com/can1357/oh-my-pi), blog.can.ac
- Codex — [openai/codex](https://github.com/openai/codex), learn.chatgpt.com/docs
- OpenCode — [sst/opencode](https://github.com/sst/opencode), opencode.ai/docs
- Amp — [ampcode.com/manual](https://ampcode.com/manual)
- Droid — docs.factory.ai
- Open Interpreter — [OpenInterpreter/open-interpreter](https://github.com/OpenInterpreter/open-interpreter),
  [terminal docs](https://www.openinterpreter.com/docs/terminal)
- Aider — aider.chat · Cline — github.com/cline/cline · Gemini CLI —
  github.com/google-gemini/gemini-cli · Cursor — cursor.com · Antigravity — Google
- Claude Code — first-hand feature knowledge.

*Fast-moving category — re-verify before committing to anything.*

## Session continuity and mobile control

Terminal multiplexers and agent-aware clients solve different problems:

- **Paseo and vendor mobile clients** preserve agent runs while rendering events, approvals, tools, and transcripts for touch screens.
- **Terminal multiplexers** preserve arbitrary shell processes, but add no value when phone terminal access is not required.
- **A session launcher** lists and opens sessions, but is not itself a readable mobile transcript viewer.

A generic terminal in a phone browser is uniform across harnesses but remains a poor touch interface. Standardize on Paseo over Tailscale rather than maintaining a second terminal-shaped mobile path.

Treat “works while the Mac is locked” as an execution-location claim, not permission to control a locked computer. A hosted Codex task can continue in OpenAI's environment after the local app disconnects; a local agent still inherits the operating system's lock, sleep, credential, and application constraints. Decide between local continuity and hosted execution by the data and trust boundary, not by the convenience headline.

- **[OpenHarness](https://github.com/autonomous-ai/openharness)** -- **RESEARCH QUEUED (added 2026-09-19).** Track as a possible agent-harness or evaluation primitive, but do not infer utility from the repository name. Review its execution model, isolation boundary, supported agents and models, evaluation and replay surfaces, observability, license, maintenance, and overlap with Pi before trialing it. It matters to this stack only if it provides a reusable capability that the current Pi sessions, isolated worker, deterministic repository gates, and advisory review skills cannot supply more simply.

- **[Open-WebUI Open Terminal](https://github.com/open-webui/open-terminal?ref=console.dev)** -- Terminal from the Open-WebUI project.

- **[Jules (Google)](https://jules.google)** -- Async coding agent (Gemini-powered) that clones your repo into a Google Cloud VM and works in the background, returning a PR. Fire-and-forget execution model; concurrent task support; "Jules Tools" CLI for scripting. Three tiers: free, Google AI Pro, Google AI Ultra (multi-agent). Evaluate as an alternative to Codex Cloud / Claude Code background tasks for backlog churn (deps bumps, test writing, small features).

- **[AgentHub (jamesrochabrun)](https://github.com/jamesrochabrun/AgentHub)** -- **Rejected for the current workflow.** Its SwiftUI monitoring, parallel terminal execution, diffs, worktrees, and GitHub surface optimize a fleet control plane. Paseo plus one parent and bounded delegation is deliberately smaller. Revisit only if measured cross-session coordination friction, rather than raw concurrency, becomes the limiting problem.

## AI coding agents -- alternatives to evaluate against Claude Code / Codex / Cursor

> User research note (2026-04-30): "read on OpenHands; OpenCode; Aider meh against Claude Code / Codex / Cursor"

- **[OpenHands](https://github.com/All-Hands-AI/OpenHands)** (formerly OpenDevin) -- OSS autonomous coding agent that runs in a sandboxed Docker environment. Multi-model, supports Anthropic / OpenAI / local. Worth comparing for the "fully autonomous agent in a sandbox" workflow.
- **[OpenCode](https://github.com/opencode-ai/opencode)** -- OSS terminal coding agent. Lightweight, BYO API key. Compare against Aider for cost-control / provider-flexibility use cases.
- **[Aider](https://aider.chat/)** -- Veteran OSS terminal coding agent. User flagged "meh" in 2026-04 notes -- worth confirming whether the gap to Claude Code / Codex has actually closed or remained.
- **[Codex CLI](https://github.com/openai/codex)** (the actual CLI, distinct from Claude Code / Cursor) -- OpenAI's official terminal coding agent. The cross-model pairing pattern: write with Claude Code, review with Codex (or reverse).

## Delta collaborative coding workspace

Reviewed 2026-10-14. [Delta](https://delta.dev/), from Zed Industries, is a
collaborative agent workspace that keeps discussion, code changes, and review
in shared threads. Its [getting-started documentation](https://delta.dev/docs/getting-started)
describes separate checkouts by default, with optional existing local checkouts.
Its distinct value is shared reasoning and review, not another model provider.

**WATCH; do not trial on a credential-rich host.** The current
[agentic safety documentation](https://delta.dev/docs/privacy-and-security/agentic-safety)
explicitly says Delta is early access, has no agent permission system, does not
sandbox agents, and does not require trust review before loading repository
configuration. Agents can make destructive tool calls without asking. Managed
checkout preparation scripts can run automatically, and applicable `direnv`
configuration can be allowed without prior trust review. A separate checkout
is not an operating-system security boundary.

Revisit when a real multi-person coding task loses important decisions between
chat and review, and shipped permission, sandbox, and repository-trust controls
or a verified external boundary can constrain it. First test only a disposable
synthetic repository without secrets. Compare review quality, recovery,
conversation/code export, and coordination time against the supported harnesses
plus ordinary pull-request review. Data retention, provider routing, billing,
licensing, and release maturity remain unverified; this documentation review is
not approval to install or expand the first-class harness set.

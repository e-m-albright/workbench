# Persistent assistants

Compare persistent personal agents, recurring work, memory, and human supervision across assistant products.

## Choosing a product for recurring work

As of 2026-12-08, these products solve different parts of delegation. A persistent assistant remembers the assignment and can bring the result back without another prompt. A cloud research computer can deliver the same artifact on demand. Neither is necessarily a better editor than an interactive model. Test the output separately from the convenience of delivery.

| Job | Representative products | What earns the extra access or cost? |
| --- | --- | --- |
| Own a standing assignment and ask for decisions | [OpenAI dots](https://openai.com/business/dots/), [Claude Duet](https://claude.com/product/claude-duet), Grok Bot, Meta Muse | It notices a meaningful change without repeated prompting and makes corrections stick. For a fixed report, compare with a simple [scheduled task](https://claude.com/docs/cowork/scheduled-tasks). |
| Research one question and return an artifact | [Perplexity Computer](https://www.perplexity.ai/products/computer), [Manus](https://manus.im/), [Genspark](https://www.genspark.ai/) | Better evidence or less review time, without requiring inbox access or permanent memory. |
| Delegate through a familiar channel or business workflow | Town, Poke, Lindy | Email, messaging or an existing workflow removes more coordination than the connector introduces. |
| Operate the assistant independently of the inference vendor | OpenClaw, Hermes Agent | Control of the working files, tool permissions and model choice justifies owning or renting the runtime. |

**Privacy is not a single switch.** [Duet](https://claude.com/resources/articles/claude-duet-safety-privacy-and-security) separates credentials from the model, but connected Claude apps carry over and disconnecting one does not erase learned information. [Dots](https://openai.com/security-and-privacy/dots-privacy/) distinguishes background research from information brought into eligible conversations; the latter can be used for training depending on settings. [Muse](https://www.meta.com/help/superintelligence/2225571704857152/) describes an initially enabled improvement setting for secure-VM interactions. Check access scope, retention, training, and deletion separately. Keep the assignment, examples of good and bad decisions, citations, and deliverables outside vendor memory so another assistant can take over.

### Google recurring work (2026-12-12)

Choose the execution surface by the work it owns.

| Surface | Appropriate job | Decision boundary |
| --- | --- | --- |
| [Gemini desktop](https://gemini.google/desktop/) and [Notebooks](https://support.google.com/gemini/answer/16972047?hl=en) | Quick questions and synthesis over selected material | Desktop retired. No additional notebook client planned. Keep canonical source files portable. |
| [Gemini tasks](https://support.google.com/gemini/answer/17094710?hl=en) | Recurring brief or monitored topic | Check account eligibility, History and connected app access. Pro and Ultra add email and topic triggers. A filter limits the assignment, not the underlying grant. |
| [Workspace minis](https://workspace.google.com/blog/product-announcements/introducing-the-gemini-agent-and-minis-in-google-workspace) | Delegated work under organizational identities | Preview starts with team minis. Personal minis refer to an individual Workspace identity. Verify rollout and administrator settings. |
| [Antigravity automations](https://antigravity.google/docs/commands/automation/) | Recurring project review in a fresh conversation | Inspect the trial run and scoped permissions. [Sidecars](https://antigravity.google/docs/sidecars/) can schedule commands. [Remote Agents](https://antigravity.google/docs/remote-agents/) move execution into a cloud environment. |

For a private reading brief, compare the assistant with a saved search over the same time window. Check a few known messages, duplicate coverage, links back to originals and time saved. Review [connected services](https://support.google.com/gemini/answer/15229592?hl=en) and [retention terms](https://support.google.com/gemini/answer/13594961?hl=en) first. Keep external material read-only and require an explicit decision before moving it into another system.

For recurring public research, keep inputs, evaluation criteria and output contracts portable. Compare a short assignment against the current instructions with identical evidence. Test open discovery separately. Score missed developments, supported claims, independent corroboration and useful surprises. A valid citation identifier proves that the source exists in the input, not that it supports the claim. [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) and [Deep Research](https://ai.google.dev/gemini-api/docs/deep-research) have different interfaces. Verify [model routing](https://ai.google.dev/gemini-api/docs/deprecations) before comparing providers.

### Mobile access to local tools (2026-12-14)

[Gemini for Mac](https://support.google.com/gemini/answer/17208717?hl=en)
can edit connected folders. Phone control requires a running Mac app,
the same account and either shared Wi-Fi or linked Bluetooth.
[Custom connected apps](https://support.google.com/gemini/answer/17209137?hl=en)
are configured on the web and available in web and mobile clients on eligible
personal accounts with History enabled. Their MCP endpoint must be
[reachable from Google](https://developers.google.com/connected-apps/gpc/troubleshooting).

[Tailscale Serve](https://tailscale.com/kb/1312/serve) restricts a service to
the private network. [Funnel](https://tailscale.com/kb/1223/funnel) makes it
publicly reachable. A virtual server is optional and adds another trust
boundary. For a cloud assistant, expose only a narrowly scoped, authenticated
interface. Keep credentials, raw records and the authority to commit changes
local. Treat incoming suggestions as untrusted data pending review.

**Client choice, 2026-12-14.** Start with [Open WebUI](https://docs.openwebui.com/getting-started/quick-start/)
for a consistent browser interface across models. Keep the model server and
terminal off the public network. Test a signed-in chat over a private connection,
including streaming and reconnection. A separate web host can keep history
available while a workstation sleeps, but local generation still needs the
workstation. Require an explicit choice before sending a conversation to a
[hosted model](models/inference.md#private-inference-away-from-the-workstation).
Consider Hermes if a recurring task needs persistent execution and recovery
across sessions. Evaluate terminal permissions separately from chat access.

### Hermes: model account and host are separate choices

Hermes documents a [ChatGPT subscription sign-in through its OpenAI Codex provider](https://hermes-agent.nousresearch.com/compare/codex). This uses eligible account access, not a general OpenAI API credit. Its [native Gemini integration](https://hermes-agent.nousresearch.com/docs/guides/google-gemini) accepts a **personal Google AI Ultra** subscription, not Google AI Pro. The third-party app allowance is separate from Antigravity; Google Search grounding and server-side Deep Research are not included through plan sign-in. Hermes says this route uses Gemini API **Unpaid Services** terms, including logging for model improvement and human review. A billing-enabled API project is a different route with different terms. A local Hermes install does not make cloud inference private.

For a trial, use the [desktop or CLI installation](https://hermes-agent.nousresearch.com/docs/getting-started/quickstart) in an isolated account or VM with public inputs and a disposable working directory. For unattended delivery, a small virtual private server removes laptop uptime from the equation but leaves patching, backups and credentials with the operator. [Hermes Cloud](https://hermesagent.com/cloud) offers managed hosting; verify whether a desired subscription login works there before paying. Hosting, model quota, and search tools are separate capabilities.

A useful trial is a public-source editor: give Hermes a fixed source set, ask what changed relative to the previous report, require primary citations, and request a short rationale for the stories it cut. Compare the draft with an interactive agent on identical inputs before scheduling discovery or giving it new tools. This is an evaluation design, not a reversal of the [runtime adoption decision](../../docs/decisions/tombstones.md).

## Nod: a familiar runtime does not settle assistant authority

The [Nod repository](https://github.com/n8n-io/nod), inspected November 27, 2026, describes n8n's separate Apache-2.0 research-preview personal assistant, not its workflow editor. It combines Pi, agent-browser, Node, containers, PostgreSQL, a credential vault, source-linked editable memory and server-side action checks. This is an architecture reference for productizing existing agent components rather than inventing another coding loop.

**WATCH the architecture; no personal-account trial is approved.** The inspected README says task data reaches the selected model, connection services are hosted by n8n by default and usage sharing starts enabled for new users. Its safety check uses model judgment, and its own tests show model-dependent unsafe-action results. Local hosting does not establish private inference or deterministic authorization. Inspect credential separation, memory provenance and correction, exact write approval, revocation and uncertain-outcome recovery before any isolated synthetic trial. Vendor demonstrations and benchmarks do not justify replacing existing personal workflows or granting broad connectors.

## Role-based onboarding and teach-by-demonstration

Grok Bot packages a persistent cloud agent as named roles such as researcher, recruiter, or market analyst. The user can describe an outcome, choose a suggested role, or demonstrate a task in the agent's browser. The product converts a successful demonstration into a draft skill and can run that skill later as a routine. Desktop and mobile clients preserve access to the same background agent.

The transferable product pattern is a short progression:

1. Start from the user's job or outcome rather than asking them to design tools and prompts.
2. Let the user demonstrate an unfamiliar workflow instead of fully specifying it in prose.
3. Turn the demonstration into an inspectable draft skill.
4. Test the skill once before allowing it to become a recurring routine.
5. Keep the routine's progress, approvals, and handoffs visible across desktop and mobile.

This lowers the setup cost for non-technical users and teaches agent use through concrete work. Named roles also make delegation easier to understand, but they are interface boundaries rather than authority boundaries. Grok Bot's official documentation says all Bots for one user share one cloud computer, files, browser sessions, and credentials. Separate Bots therefore belong to one trust domain and must not imply isolation. Its model-based approval review can help triage prompts, but it is not a deterministic security boundary.

### Disposition

Adopt the onboarding sequence as a design reference, not the hosted credential model or a standing roster of named agents. If Workbench gains a repeated non-coding workflow, begin with an outcome-specific template and a demonstration-to-draft-skill flow. Require inspection and one successful supervised run before scheduling. Preserve explicit capability scope, deterministic policy, and least privilege underneath any friendly role metaphor.

The evidence is early. Official material establishes the interface and shared-runtime design. Early community reports broadly agree that setup is unusually approachable and that demonstrations and recurring monitoring are the distinctive features, but reports of execution quality are mixed. There is not enough independent head-to-head evidence to claim that Grok Bot produces better outcomes than Perplexity Computer. The supported conclusion is narrower: it is easier to start, not proven safer or more reliable to trust.

Y Combinator's [The Rise Of AI Coworkers](https://www.youtube.com/watch?v=y1-9yeYLJUo), title/channel verified and transcript sections inspected 2026-12-09, adds useful implementation questions rather than independent evidence of reliable autonomy. At 14:51–17:10, the builders discuss bots not knowing whose instructions have authority and describe owners, managers, collaborators, and scoped credentials; they explicitly say authorization is not solved industry-wide. At 35:25–36:19, they contrast software's executable checks and concentrated context with fragmented knowledge work. At 43:56–49:43, the discussion moves from expensive model review toward enforceable architectural rules. The concrete example forbids imports between renderer and main-thread code; it is not static proof of runtime latency. Reuse the method: make authority explicit, define a checkable completion condition, and move recurring deterministic mistakes into code. Product-team anecdotes and a seven-week launch are not a comparative outcome or safety benchmark.

Reviewed 2026-08-30. Sources: [Grok Bot](https://x.ai/bot), [overview](https://docs.x.ai/grok-bot/overview), [skills, routines, and automations](https://docs.x.ai/grok-bot/skills-routines-and-automations), [approvals, security, and privacy](https://docs.x.ai/grok-bot/approvals-security-and-privacy), [FAQ](https://docs.x.ai/grok-bot/faq), [Perplexity Computer](https://www.perplexity.ai/products/computer), and early [Hacker News discussion](https://news.ycombinator.com/item?id=49261514).

## Persistent personal agents to monitor

[Lefos](https://earendil.com/posts/announcing-pi-and-lefos/) is an adjacent email-first assistant in public alpha. Its durable channel and collaborative correspondence are worth watching alongside dedicated agent computers. The cited first-party announcement does not establish every integration or communication channel claimed in secondary summaries; verify those before comparing permissions.

| Product | Published mechanism | Open question for a serious deployment |
| --- | --- | --- |
| [Meta Muse](https://research.meta.ai/blog/security-and-safety-for-ai-agents-our-approach-with-muse) | Dedicated cloud computer; separate credential service and privileged connector workers; Sentinel mediates connector actions and network egress; credential surrogation keeps real tokens outside the agent runtime | How completely the boundary covers new connectors, browser behavior, and recovery from mistaken actions; Meta presents this as its design, not an independent security audit |
| [Grok Bot](https://x.ai/news/designing-grok-bot) | Persistent named Bots with a cloud computer, memory, routines, and visible transcripts | [Security documentation](https://docs.x.ai/grok-bot/security) says a user's Bots share files and browser sessions; examine default network policy, action-review coverage, routine retention, and separation between roles and actual authority |
| [OpenAI Dots](https://help.openai.com/en/articles/20001529-dots-privacy-security-and-safety-faqs) | Persistent context, existing plugin connections, proactive research, action rules, auto-review, and activity view | Plugin permissions span Dots, ChatGPT, Work, and Codex; individual dot memories cannot currently be inspected or edited; verify action coverage, revocation, retention, and whether review is backed by deterministic enforcement |

Monitor these products for five concrete changes: stronger credential isolation; action approval bound to exact parameters and version; a recoverable state machine for uncertain effects; visible, correctable memory and complete run history; and enterprise controls that narrow agent authority below the user's full source permissions. Benchmark a complete recurring task, including correction and cleanup, rather than counting successful demos or autonomous turns. Muse's separated permission authority is an architecture reference; Grok Bot's routine transcript is a usability reference; Dots shows the importance of permission and memory lifecycle across a broader product suite.

The same scrutiny applies to corporate and regulated use. Vendor approvals and model review can help users supervise work, but application-owned credentials, source-side restrictions, durable audit, and read-back remain necessary for consequential writes. Contractual coverage and feature eligibility need validation for the exact workspace and connector configuration before protected data is connected.

- **[Lefos](https://earendil.com/posts/announcing-pi-and-lefos/)** -- **WATCH (reviewed 2026-10-02).** Earendil's email-first collaborative assistant is a reference for open-channel interaction and gradually earned authority. The first-party announcement establishes public alpha and email collaboration; additional claims in a supplied summary about Telegram or integrations remain unverified. Revisit when a recurring communication workflow needs shared human-agent correspondence and its credential, approval, and retention model can be inspected.

## Personal AI assistants / always-on agents (2026-07 watch)

A distinct category from coding harnesses and agent SDKs: persistent assistants
that live in your messaging channels, hold cross-session memory, and act on your
behalf. Same skepticism applies as Tier-3 harnesses (they hide a lot, and the
self-hosted ones are a standing security surface — broad machine access + inbound
messages from many channels). Watch, not adopt, until one earns trust.

- **[OpenClaw](https://openclaw.ai/)** -- The viral one (200k+ GitHub stars). Local-first OSS personal agent by Peter Steinberger (PSPDFKit), BYOK, 24 messaging channels (WhatsApp/Telegram/Slack/iMessage/Signal/...), community plugin ecosystem, writes its own skills. Governance moved to a 7-person steering committee after Steinberger joined OpenAI (early 2026). Biggest open question for us: the attack surface of an autonomous agent bridged to every inbox.
- **[Hermes Agent](https://hermes-agent.org/)** -- Self-hosted personal agent with persistent memory, messaging gateways, and multiple execution backends. Both the coding and automation decisions are settled in [tombstones](../../docs/decisions/tombstones.md); use their revisit conditions rather than treating this as an active trial.
- **[Town](https://www.town.com/)** -- Proprietary, email-native EA: you get an `@town.com` address and delegate like to a human assistant (inbox, calendar, Slack, docs). Founded by ex-Plaid CTO + ex-Google applied-AI lead; $55M Series A from a16z/Forerunner (Jun 2026). The polished rent-don't-own pole of this category.
- **[Poke](https://poke.com/)** (The Interaction Company) -- Messaging-native agent: no app, you text it (iMessage/SMS/Telegram/WhatsApp) and it acts on email/calendar/files -- drafts replies, reschedules, books travel. Launched Mar 2026; $300M valuation (Spark/General Catalyst); first third-party AI agent approved on Apple's Messages for Business (Jun 2026). Town's competitor with texting instead of email as the interface.
- **[Lindy](https://www.lindy.ai/)** -- Cloud "AI employee" -- proactive email management, scheduling, business workflow automation. The no-code/business-buyer pole; less interesting to us than the self-hosted options but a category anchor.
- **[Claude](https://claude.com/blog/cowork-is-now-claude)** (Anthropic; Cowork consolidated into Claude) / **Perplexity Computer** -- The frontier-lab managed takes: autonomous desktop work and cloud agent grounded in live web research respectively. Anthropic's September 2026 consolidation and its separate [Claude Docs](https://support.claude.com/en/articles/16923645-get-started-with-claude-docs) surface are strategically notable: the general Claude product is absorbing agentic work and document creation instead of keeping Cowork as a separate destination. Track whether this removes the need for a standalone personal-work agent, but do not mirror broad consumer surfaces in Workbench without a recurring coding or private-workflow gap and an acceptable data boundary.

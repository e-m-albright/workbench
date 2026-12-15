# Browser Tooling for AI Agents

> **Last reviewed**: 2026-09-08 - clarified that dedicated search and direct URL reads precede full browser use for public research; retained the local Agent Browser plus Playwright stack for rendered pages and interaction.

A tiered system for web retrieval, inspection, testing, and debugging from an AI agent. Pick the cheapest tier that does the job. **Use dedicated search for discovery, direct URL reads for known sources, Playwright for deterministic code, and Agent Browser for rendered-page exploration and supervised interaction.** No browser MCP servers are loaded.

The tools sit at different layers: Playwright is the automation framework for known workflows, production jobs, and regression tests; Agent Browser is the agent-native control CLI for unfamiliar pages and interactive diagnosis. Both ultimately control Chrome over CDP.

---

## The tiers

| Tier | Tool | Job | Cost shape |
|------|------|-----|-----------|
| **0** | Dedicated web search and direct URL reader | Discover and read public sources without launching Chrome | one search, a bounded source shortlist, then direct reads |
| **1** | Playwright tests and helpers | Regression net, stable portal workflow, deterministic scrape | implementation cost, then no model navigation cost |
| **2** | `agent-browser` CLI | Rendered-page inspection, interaction, and diagnostics | ~200–400 tokens / page · no MCP tax |
| **5** | Stagehand (per-project) | Long agentic flows, selector-resilient | LLM tokens / run |
| ~~3a~~ | ~~Playwright MCP~~ | dropped — agent-browser covers it | was ~13.7k always-on |
| ~~4~~ | ~~Chrome DevTools MCP~~ | dropped — launch ad-hoc if ever needed | was ~18k always-on |

---

## Tier 0 — Search and direct reading

For current public information, start with the harness's dedicated web-search tool. In Pi, `agent_browser_web_search` is an optional companion tool using a machine-local provider configuration; it does not launch Chrome. Workbench does not distribute an Exa connector or search credentials. Start with one high-signal query and allow at most one focused follow-up unless exhaustive research was explicitly requested and the first results are insufficient.

Once a source URL is known, read it directly. In Pi, `agent_browser read <url>` returns readable text through the lightest available reader; the installed proxy may still launch a contained browser. Shortlist sources before opening them, batch independent extraction where supported, and stop when the available evidence answers the request. Escalate to Tier 2 only for rendered state, JavaScript-only content, authentication, interaction, screenshots, or browser diagnostics.

To evaluate [Exa Search](https://exa.ai/docs/reference/search), use public questions with known misses. Hide provider names, hold the result count and date range fixed, and count unique primary sources that change the answer. Check highlights against originals and deduct duplicates and unsupported claims. Consider [Monitors](https://exa.ai/docs/monitors/quickstart) only if timely discovery warrants a webhook and a second schedule.

## Tier 1 — Playwright tests in CI

**Goal**: Catch regressions automatically, forever, free per run.

```bash
# Inside a pnpm project with Playwright declared; use the existing manager otherwise
pnpm exec playwright install chromium
pnpm exec playwright test
```

**WebRTC / Daily.co setup** — Daily's "headless robot" pattern uses Chromium launch flags:

```typescript
// playwright.config.ts
use: {
  launchOptions: {
    args: [
      '--use-fake-ui-for-media-stream',       // skip permission prompt
      '--use-fake-device-for-media-stream',   // test-pattern video
      '--use-file-for-fake-audio-capture=fixtures/audio.wav',
      '--use-file-for-fake-video-capture=fixtures/video.y4m',
    ],
  },
}
```

**When to write Tier 1 automation**: after root-causing a bug, or when a repeated portal workflow has known routes, selectors, validation rules, and approval boundaries. Use a test for regression coverage and a small headed helper for supervised authenticated workflows.

---

## Tier 2 — Token-cheap CLIs

### agent-browser

```bash
# Already installed globally via dotfiles (macos/brew.sh)
agent-browser open https://example.com
agent-browser inspect "button:has-text('Submit')"
agent-browser screenshot --output /tmp/page.png
```

**Best for**: "Did the deploy land? What does this study look like? Smoke-check this page."

### Removed: PinchTab

The local control-server experiment was removed on 2026-07-30. Its proposed job - persistent, visible, authenticated agent browsing - is now covered by Agent Browser profiles, headed sessions, streaming, and the native Pi wrapper. The always-on HTTP control plane added attack surface and operational state without a demonstrated workflow advantage. Reconsider only if multiple independent clients need to share and orchestrate one durable local browser service.

---

## Dropped: browser MCP servers (2026-06-09)

Playwright MCP and Chrome DevTools MCP were removed from `agents/shared/mcp-servers.json`. An MCP server taxes every session's context with its tool schemas whether or not browsing occurs; Agent Browser plus Pi's native wrapper provides the interactive agent-facing control surface on demand.

If you ever need DevTools-style perf/network/console forensics, launch it **ad-hoc** for that one session and drop it after — don't make it standing:

```bash
npx chrome-devtools-mcp@latest         # one-off, not in the managed config
```

Note: Playwright-the-*framework* (Tier 1 tests) is a different layer than Playwright-*MCP* (agent control). We keep the framework, drop the MCP.

---

## Tier 5 — Stagehand (per-project)

```bash
# Inside the project
npm install @browserbasehq/stagehand
```

```typescript
import { Stagehand } from '@browserbasehq/stagehand';

const stagehand = new Stagehand({ env: 'LOCAL' });
await stagehand.init();
await stagehand.page.goto('https://example.com');
await stagehand.page.act('click the submit button');
const data = await stagehand.page.extract({ instruction: 'get the order total' });
```

**Reach for it when**: A test flow spans many screens where the UI redesigns frequently and selector-based tests rot faster than they catch bugs.

**Skip it when**: Selector-based Playwright tests are still working — Stagehand costs LLM tokens per run.

---

## Kitesurf: watch, not adopted

Reviewed 2026-11-14. [Kitesurf](https://developers.cloudflare.com/browser-run/kitesurf/)
is Cloudflare's experimental browser engine, not a replacement for Agent Browser's
control interface. It executes JavaScript, builds the DOM and renders output
without Chromium, and exposes the Chrome DevTools Protocol. Compatibility with
Agent Browser's snapshots and actions still needs a measured trial. It was
[open-sourced](https://blog.cloudflare.com/kitesurf-open-source/) on November 13
under Apache 2.0; [self-hosting](https://github.com/cloudflare/kitesurf) on Workers
requires a paid plan and an authentication layer.

Its prospective advantage is lower-resource, disposable execution on Workers,
not a new class of browser task or an established latency or token improvement.
Cloudflare's 14-URL benchmark reports 3–7 times lower CPU or memory use, but
1.7–1.8 times slower wall time than warm Chromium. These are vendor measurements,
not results from this stack. Current documented limitations include persistent
authenticated sessions, bot-challenge handshakes, video and WebGL; rendering is
not pixel-perfect.

Keep it on watch until recurring public, JavaScript-dependent extraction makes
browser resources or cloud concurrency a measured constraint, or documented
session support materially improves. Compare extraction correctness, CDP snapshot
and action compatibility, latency and resources against headless Chromium and a
direct text reader. Signed-in shopping carts and other authenticated portal
workflows are not the first trial. No installation, deployment or standing MCP
server is warranted now.

Avoid conflating invisible operation with a lighter engine: headless Chromium
already avoids desktop windows. Prefer headless execution where the owning
workflow permits and verifies it; explicit visual inspection and manual login
remain separate choices. Do not use another engine to bypass a provider's
security challenge.

## Production browser criteria

Cloudflare Browser Run packages several capabilities that matter when browser automation becomes a maintained service: live inspection, human takeover and handback, direct Chrome DevTools Protocol access, session recordings, console and network evidence, and resumable sessions. These are useful requirements, not a present adoption case. The local stack already provides supervised browser visibility and diagnostics without another hosted control plane.

WebMCP is an experimental browser interface through which a page declares semantic actions to an agent. It could be more stable and token-efficient than reconstructing intent from the Document Object Model. Keep it on watch until browser support, tool provenance, user consent, and authorization semantics mature. A site-advertised action is untrusted content, and an authenticated browser session must not silently lend all of its authority to that action.

Adopt a hosted browser only when a recurring workload needs cross-machine availability, high concurrency, durable recordings, or human takeover that the local stack cannot supply. Respect robots controls and stop on anti-bot or CAPTCHA gates rather than treating infrastructure as a bypass.

## Common workflow

1. User reports a UI bug.
2. **Tier 2** (`agent-browser`): inspect and reproduce from a quick page snapshot or supervised headed session.
3. **Ad-hoc** (`chrome-devtools-mcp` for one session): only if a performance problem needs diagnostics Agent Browser cannot provide.
4. **Tier 1** (Playwright): write a regression test, deterministic reader, or headed portal helper once the flow is known.

For greenfield long flows, consider **Tier 5** (Stagehand) instead of Tier 1 if the UI is volatile.

---

## What we skip and why

- **Claude in Chrome / browser extensions**: can't run headless, can't run in CI.
- **Browserbase cloud (Stagehand managed)**: optional. Only if we hit captcha/anti-bot or need cross-machine session replay. Local Stagehand covers most needs free.
- **Browser-use** (the SDK): overlaps with Stagehand. Pick one.

---

## Sources

- *Playwright vs. Chrome DevTools MCP: Driving vs. Debugging* — covers the cost/specialty split
- *I Tested Every Browser Automation Tool for Claude Code* — token benchmarks
- *Daily.co: How to make a headless robot to test WebRTC* — fake-device flags
- *Stagehand* — Browserbase, https://github.com/browserbase/stagehand
- *agent-browser* — Vercel Labs, https://agent-browser.dev
- Cloudflare, [Browser Run: give your agents a browser](https://blog.cloudflare.com/browser-run-for-ai-agents/), 2026-04-15
- Cloudflare, [Give any website a WebMCP interface](https://blog.cloudflare.com/webmcp/), 2026-08-06

## Managed browser automation and portal integrations

These are application-layer platforms for turning legacy healthcare portals into reliable workflows or APIs, not general replacements for the local Playwright plus Agent Browser stack. Track them as category references when a product must operate authenticated, API-less systems at production scale.

- **[Asteroid](https://asteroid.ai/)** -- Managed integration platform for EHRs, payer portals, registries, and desktop applications, with a catalogue of existing healthcare connectors and human oversight for difficult runs. Its current positioning is HIPAA-compliant healthcare integration rather than horizontal browser infrastructure. **Verdict: watch as the managed API-over-legacy-portals option.** Evaluate when regulated portal coverage, credential handling, and operational review would otherwise require building an internal browser-automation service.
- **[CloudCruise](https://cloudcruise.com/)** / [Run API](https://docs.cloudcruise.com/run-api/start-a-run) -- Managed healthcare browser automation with an agent-assisted workflow builder, reusable parameterized scripts, self-healing execution, webhooks, delegated authenticated users, and dry runs. **Verdict: watch as the workflow-runtime option.** Evaluate when a product needs repeatable payer or EHR workflows behind an API and compare its generated-script maintainability and failure recovery directly with deterministic Playwright.

**Decision rule:** do not add either to the standing coding-agent stack. For generic cloud-browser infrastructure, compare Browserbase, Anchor, Kernel, and Steel; for local exploration and regression coverage, keep Agent Browser and Playwright. Revisit Asteroid or CloudCruise only for a concrete legacy-portal integration workload where managed authentication, compliance, and run operations justify a vendor dependency.

- **[Browserbase](https://www.browserbase.com/)** -- Managed headless-browser infrastructure built for AI agents. Run Playwright/Puppeteer at scale without provisioning Chromium yourself; includes session recording, stealth/anti-bot handling, and proxy management. Evaluate for any agent workflow that needs to drive a real browser (form filling, scraping, web-based tool use). Likely cheaper and more reliable than rolling our own browser pool.

- **[Claude in Chrome (beta)](https://code.claude.com/docs/en/chrome)** -- Anthropic's official Chrome extension + `claude --chrome` / `/chrome` slash command for browser automation: live debugging, design verification, form filling, data extraction, authenticated-app interaction. Requires Chrome/Edge, extension v1.0.36+, Claude Code v2.0.73+, direct Anthropic plan. **Anthropic-specific alternative to Agent Browser or Playwright MCP** for browser-tied workflows.

## Browser products to compare

- **[ChatGPT Atlas (OpenAI)](https://chatgpt.com/atlas)** -- OpenAI's AI-native browser (launched late 2025). ChatGPT is the default address bar / sidebar / agent on every page; reads what's on screen and can take actions (form fill, navigation, multi-tab workflows) inside an authenticated browser session. Mentioned in Garry Tan's "20x Company" video as part of the toolchain that lets tiny teams operate at scale. Compare against **Claude in Chrome** (already tracked) -- Atlas is a *whole browser*, Claude in Chrome is an *extension on top of Chrome*. The browser-as-product positioning makes Atlas more aggressive about agent context (sees everything) and more concerning for privacy boundaries. Worth evaluating side-by-side if browser automation is core.

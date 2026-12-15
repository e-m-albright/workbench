"""Shared constants, error type, and filesystem primitives for the workbench CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from workbench import preview

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / "agents"
DATA_REL = Path(".local/share/workbench")
LEGACY_VAULT_PRIVATE_PATH = "~/code/private/*/vault/**"
MEETING_RECORDINGS_PRIVATE_PATH = "~/code/private/*/vault/work/.data/comm/meeting/recordings/**"
APPLICATION_SUPPORT_PRIVATE_PATH = "~/Library/Application Support/**"
HARD_DENY_PATHS_DEFAULT = """\
# Machine-local paths denied to every managed agent authority, including unrestricted.
/**/confidential
/**/confidential/**
~/Library/CloudStorage/GoogleDrive*
~/Library/CloudStorage/GoogleDrive*/**
~/Library/Mail
~/Library/Mail/**
~/Library/Containers/com.apple.mail
~/Library/Containers/com.apple.mail/**
~/Library/Group Containers/group.com.apple.mail
~/Library/Group Containers/group.com.apple.mail/**
~/Library/Containers/com.microsoft.Outlook
~/Library/Containers/com.microsoft.Outlook/**
~/Library/Group Containers/UBF8T346G9.Office/Outlook
~/Library/Group Containers/UBF8T346G9.Office/Outlook/**
~/Library/Application Support/Google/Chrome
~/Library/Application Support/Google/Chrome/**
~/Library/Application Support/Microsoft Edge
~/Library/Application Support/Microsoft Edge/**
~/Library/Safari
~/Library/Safari/**
~/Library/Containers/com.apple.Safari
~/Library/Containers/com.apple.Safari/**
~/.local/share/workbench/connectors/google
~/.local/share/workbench/connectors/google/**
"""
PRIVATE_PATHS_DEFAULT = f"""\
# Machine-local raw-source and private-data denylist. Unrestricted sessions own changes.
{MEETING_RECORDINGS_PRIVATE_PATH}
~/code/private/*/.ai/state/**
~/code/private/*/.artifacts/**
~/code/private/*/.attachments/**
~/code/private/*/artifacts/**
~/code/private/*/.tmp/**
{APPLICATION_SUPPORT_PRIVATE_PATH}
"""
CODEX_APPENDIX = """\

## Codex-Specific

- This project uses AGENTS.md as its primary instruction file.
- When CODEX.md exists at a project root, it is a symlink to AGENTS.md.
- Follow the same verification, testing, and minimal-change conventions as Claude Code.
"""
# Retired capabilities: name -> why. Each mapping is both the enforcement list
# (sync removes, drift flags) and the record of the decision — the single
# source for anything code can turn off. Tool/approach rejections with no code
# switch stay in docs/decisions/tombstones.md.
RETIRED_SUBAGENTS = {
    "code-reviewer": (
        "trigger-identical to the review skill ('review this', 'code review')"
        " with no isolated-context benefit the skill lacks — the same overlap"
        " rationale that retired legacy-modernizer"
    ),
    "debugger": "the systematic-debugging skill owns root-cause investigation",
    "docs-scribe": (
        "ordinary documentation updates gain too little from an isolated"
        " context beyond project rules and the project-files skill"
    ),
    "error-detective": "the systematic-debugging skill can analyze supplied logs and traces",
    "legacy-modernizer": (
        "planning, execution, testing, and dependency skills already cover"
        " incremental modernization without another overlapping trigger"
    ),
    "performance-engineer": (
        "performance work does not recur enough to justify a permanently deployed specialist"
    ),
    "security-auditor": "the portable security-review skill owns deep security audits",
    "shellcheck-reviewer": "project-native ShellCheck gates own shell verification",
    "test-writer": "the portable testing skill owns test design and TDD guidance",
}
RETIRED_SKILLS = {
    "paseo-management": (
        "retired 2026-12-14 because private web access needs no coding daemon."
        " Revisit only if mobile coding sessions become necessary"
    ),
    "archify": (
        "retired 2026-10-20: diagram generation did not earn its upkeep or use;"
        " use Mermaid for small diagrams and native HTML/SVG for richer views."
        " Revisit only when repeated diagram work demonstrates a missing capability"
    ),
    "dep-audit": (
        "renamed and expanded as dependency-upgrades, which owns both read-only"
        " audits and requested upgrade execution"
    ),
    "agentic-e2e-debugging": (
        "its browser/service/commit workflow overlapped systematic-debugging"
        " plus browser-tooling and assumed authority that does not generalize"
    ),
    "context-session-breakdown": (
        "the compatibility window has closed; handoff and reflect own its two former intents"
    ),
    "converge": (
        "its metric engine, language packs, and prescriptive loop overlapped"
        " the code-health lenses and project-owned gates"
    ),
    "improvement-hunt": (
        "the compatibility window has closed; project-health-review is the sole comprehensive audit"
    ),
    "migration-writer": (
        "a Goose/Drizzle/sqlc stack skill deployed globally — the exact"
        " category the 'globally installed stack skills' tombstone retired;"
        " revive inside a project that uses those tools"
    ),
    "skill-creator": (
        "superseded by the skill-authoring port of the same upstream source;"
        " the stale deployed fork duplicated its triggers on every harness"
    ),
}
RETIRED_PI_EXTENSIONS = {
    "presets.ts": (
        "the sole dev preset duplicated native tool settings and ordinary instructions;"
        " preserve permission enforcement in the permission policy instead"
    ),
    "worker.ts": (
        "replaced by Pi's installed upstream subagent example; worktree preparation"
        " and adoption belong to the parent, not a maintained background lifecycle"
    ),
    "lib/worker-core.ts": "retired with the custom worker implementation",
    "consult.ts": (
        "retired because the second-opinion command did not justify its maintained"
        " subprocess and authentication surface; use an explicit independent review"
        " when the decision warrants one"
    ),
    "google-readonly.ts": (
        "retired 2026-10-20: broad Google tools were already blocked by policy;"
        " remove their registration and authorization surface while preserving denials."
        " A future integration needs a bounded workflow in its owning layer"
    ),
    "closeout-governor.ts": (
        "final-answer wording heuristics triggered extra model turns without proving value;"
        " repository verification gates and shared closeout instructions own completion."
        " Revisit only if missed verification causes measured failures those controls cannot catch"
    ),
    "apple-notes.ts": (
        "retired 2026-09-14 because Apple Notes is outside the coding-agent data boundary;"
        " no shell or connector fallback is permitted"
    ),
    "change-directory.ts": (
        "agents can work across repositories directly; changing the session root"
        " mid-conversation added lifecycle complexity without useful capability"
    ),
    "discovery-telemetry.ts": (
        "the five-day telemetry trial answered its question; the collector"
        " was retired with the lesson preserved in tombstones.md"
    ),
    "git-status.ts": (
        "renamed to footer.ts — the file is the whole Pi footer (context,"
        " quota, cost, model), and git state is a minority of it"
    ),
    "transcript-reader.ts": (
        "retired 2026-08-26 after native fullscreen made the custom transcript"
        " navigator unnecessary for the owner's workflow"
    ),
    "worker-core.ts": (
        "moved to extensions/lib/ — Pi loads every top-level extensions/*.ts as"
        " an extension, so a plain helper module without a factory export"
        " aborted startup"
    ),
}
RETIRED_PI_PROVIDERS = {
    "lm-studio": (
        "replaced 2026-08-28 by the open-source oMLX runner after local inference"
        " returned with multi-model routing and prefix-cache requirements"
    ),
}
RETIRED_PI_SETTINGS = {
    "defaultPreset": "native defaultTools replaces the retired preset framework",
    "worker": "the upstream subagent example has no custom background-worker settings",
    "consult": "the second-opinion command is retired",
}
RETIRED_PI_SANDBOX_PROFILES = (
    "agent-restricted.sb",  # Replaced by the default-deny native runtime.
    "pi-hosted-code.sb",
    "pi-hosted-control.sb",
    "pi-hosted-open.sb",
    "pi-local-code.sb",
    "pi-local-open.sb",
    "pi-frontier.sb",
    "pi-private.sb",
    "pi-architect.sb",
    "pi-superuser.sb",
)
RETIRED_AGENT_SHELL_FILES = ("codex-external-sandbox.py", "native-pi-status.mjs")
RETIRED_PI_STATE_PATHS = (
    ".local/state/workbench/pi-discovery",
    ".pi/agent/presets.json",
    ".pi/agent/presets.json.bak",
)
VENDORS = ("claude", "codex", "pi", "antigravity")
VENDOR_CHOICES = (*VENDORS, "all")
CLAUDE_DEFAULTS = {"model": "opus", "effortLevel": "medium"}
CODEX_DEFAULTS = {"model": "gpt-6.1-sol", "model_reasoning_effort": "medium"}

# Sandbox policy deployed to (and drift-checked against) ~/.claude/settings.json.
# Single source so `sync` (the writer) and `drift` (the verifier) never diverge.
#
# The catastrophe guards — rm -rf, disk erase, git reset --hard, --no-verify, …
# — live in permissions.json plus the guard hooks and are independent of this
# block. This layer is *containment*: it caps writes and secret reads on the
# default sandboxed path. filesystem.allowWrite re-opens regenerable tool caches
# (uv, pip, …) so the Python check gate runs in-sandbox instead of failing on
# ~/.cache. Network Git and gh exclusions and approval-gated unsandboxed retries
# preserve direct native Claude use. Managed launchers apply the shared outer boundary;
# the catastrophe guards above still apply to every retry.
#
# allowedDomains opens package registries and GitHub so installs, fetches, and
# read-only gh calls work inside the sandbox. Sandboxed commands can reach the
# keychain, so a push chained with other commands could authenticate; the
# destructive guard makes git push and gh writes run alone, where they match
# excludedCommands and go through review. trustd.agent lets Deno and Go verify
# TLS certificates. excludedCommands entries must match every part of a call,
# so agents run them alone; git commit is excluded because hooks start Docker.
CLAUDE_SANDBOX = {
    "enabled": True,
    "failIfUnavailable": True,
    "allowUnsandboxedCommands": True,
    "network": {
        "allowLocalBinding": True,
        "allowedDomains": [
            "pypi.org",
            "files.pythonhosted.org",
            "registry.npmjs.org",
            "jsr.io",
            "registry.terraform.io",
            "releases.hashicorp.com",
            "github.com",
            "api.github.com",
            "objects.githubusercontent.com",
        ],
        "allowMachLookup": ["com.apple.trustd.agent"],
    },
    "filesystem": {
        "allowWrite": [
            "~/.cache",
            "~/Library/Caches/deno",
            "~/.local/share/uv",
            "~/.tenv",
            "~/.agent-browser",
        ],
        "denyRead": [
            "~/.ssh",
            "~/.gnupg",
            "~/.aws",
            "~/.config/gcloud",
            "~/Library/Keychains",
        ],
        "denyWrite": [
            "~/.ssh",
            "~/.gnupg",
            "~/.aws",
            "~/.config/gcloud",
            "~/Library/Keychains",
        ],
    },
    "excludedCommands": [
        "git push",
        "git push *",
        "git fetch",
        "git fetch *",
        "git pull",
        "git pull *",
        "gh",
        "gh *",
        "git commit *",
        "docker compose *",
        "ps",
        "ps *",
        "pgrep *",
        "open *.pdf",
        "open *.html",
        "open *.png",
    ],
}


# Context for the auto mode classifier, added to its built-in rules ("$defaults").
# Claude Code reads autoMode only from user and managed settings, not a checkout.
CLAUDE_AUTO_MODE = {
    "environment": [
        "$defaults",
        "The Workbench repository (a checkout named workbench under ~/code) is the user's own "
        "agent-configuration source. Editing, testing, and committing files in that checkout "
        "is ordinary development work, not self-modification. Running `workbench sync` and "
        "editing files under ~/.claude, ~/.codex, or ~/.pi still change the live agent "
        "configuration and remain self-modification.",
        "Docker Compose services started from a checkout, such as its local development "
        "database, are disposable development resources owned by the user.",
    ],
    "allow": [
        "$defaults",
        "Read-only Salesforce CLI calls against an org the user already authenticated: "
        "`sf data query`, `sf org list`, and `sf api request rest` with the GET method. "
        "Printing or exporting access tokens remains credential materialization.",
    ],
}


class WorkbenchError(RuntimeError):
    """A source or deployed configuration cannot be handled safely."""


def load_json(path: Path, default: Any = None) -> Any:
    if not preview.exists(path):
        return default
    try:
        return json.loads(preview.read_text(path))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkbenchError(f"invalid JSON: {path}: {exc}") from exc


# Paths rewritten since the last drain, recorded by write_text so sync can
# report what it actually changed instead of an unconditional OK line.
_changed_paths: list[Path] = []


def record_changed_path(path: Path) -> None:
    """Include a replaced tree or removed path in sync's existing change summary."""
    if path not in _changed_paths:
        _changed_paths.append(path)


def drain_changed_paths() -> list[Path]:
    drained = list(_changed_paths)
    _changed_paths.clear()
    return drained


def _backup(path: Path) -> None:
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))


def write_text(
    path: Path,
    content: str,
    *,
    executable: bool = False,
    mode: int | None = None,
) -> bool:
    plan = preview.current()
    if plan is not None:
        before = len(plan.operations)
        plan.write(
            path, content, mode=mode if mode is not None else (0o755 if executable else None)
        )
        return len(plan.operations) != before
    current = path.read_text() if path.exists() else None
    if current == content:
        desired_mode = mode
        if desired_mode is None and executable:
            desired_mode = path.stat().st_mode | 0o111
        if desired_mode is not None and (path.stat().st_mode & 0o777) != (desired_mode & 0o777):
            path.chmod(desired_mode)
            _changed_paths.append(path)
            return True
        return False
    existing_mode = path.stat().st_mode & 0o777 if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content)
    if mode is not None:
        tmp.chmod(mode)
    elif existing_mode is not None:
        tmp.chmod(existing_mode | (0o111 if executable else 0))
    elif executable:
        tmp.chmod(tmp.stat().st_mode | 0o111)
    tmp.replace(path)
    _changed_paths.append(path)
    return True


def ensure_private_path_policy(path: Path) -> bool:
    """Install the default denylist and narrow the retired whole-vault exclusion."""
    if not preview.exists(path):
        return write_text(path, PRIVATE_PATHS_DEFAULT, mode=0o600)

    lines = preview.read_text(path).splitlines()
    migrated = [
        MEETING_RECORDINGS_PRIVATE_PATH if line == LEGACY_VAULT_PRIVATE_PATH else line
        for line in lines
    ]
    for required in (MEETING_RECORDINGS_PRIVATE_PATH, APPLICATION_SUPPORT_PRIVATE_PATH):
        if required not in migrated:
            migrated.append(required)
    deduplicated = list(dict.fromkeys(migrated))
    return write_text(path, "\n".join(deduplicated) + "\n", mode=0o600)


def ensure_hard_deny_policy(path: Path) -> bool:
    """Install invariant agent exclusions while preserving machine-local additions."""
    required = [
        line for line in HARD_DENY_PATHS_DEFAULT.splitlines() if line and not line.startswith("#")
    ]
    if not preview.exists(path):
        return write_text(path, HARD_DENY_PATHS_DEFAULT, mode=0o600)
    lines = preview.read_text(path).splitlines()
    for item in required:
        if item not in lines:
            lines.append(item)
    return write_text(path, "\n".join(lines) + "\n", mode=0o600)


def write_json(path: Path, value: Any, *, mode: int | None = None) -> bool:
    return write_text(path, json.dumps(value, indent=2) + "\n", mode=mode)


def copy_file(source: Path, destination: Path, *, executable: bool = False) -> bool:
    return write_text(destination, source.read_text(), executable=executable)


def _settings(path: Path) -> dict[str, Any]:
    raw = load_json(path, {})
    if not isinstance(raw, dict):
        raise WorkbenchError(f"settings must be a JSON object: {path}")
    return raw


def _string_array(path: Path) -> list[str]:
    raw = load_json(path, [])
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise WorkbenchError(f"expected a string array: {path}")
    return raw


def _installed_plugins(vendor: str, output: str) -> dict[str, bool]:
    """Map installed plugin id -> enabled state from vendor CLI JSON output.

    Both vendor CLIs expose an ``enabled`` boolean per installed plugin
    (verified against claude and codex 0.144.4 `plugin list --json`), so
    verification can require declared plugins to be installed AND enabled.
    """
    try:
        parsed = json.loads(output)
    except json.JSONDecodeError as exc:
        raise WorkbenchError(f"invalid {vendor} plugin inventory: {exc}") from exc
    if vendor == "claude":
        if not isinstance(parsed, list):
            raise WorkbenchError("Claude plugin inventory must be an array")
        return {
            item["id"]: bool(item.get("enabled", True))
            for item in parsed
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
    if not isinstance(parsed, dict) or not isinstance(parsed.get("installed"), list):
        raise WorkbenchError("Codex plugin inventory must contain installed plugins")
    return {
        item["pluginId"]: bool(item.get("enabled", True))
        for item in parsed["installed"]
        if isinstance(item, dict) and isinstance(item.get("pluginId"), str)
    }


def _home_env(home: Path) -> dict[str, str]:
    return {**os.environ, "HOME": str(home)}


def _list_plugins(vendor: str, home: Path) -> dict[str, bool]:
    result = subprocess.run(
        [vendor, "plugin", "list", "--json"],
        capture_output=True,
        text=True,
        env=_home_env(home),
    )
    if result.returncode:
        raise WorkbenchError(f"{vendor} plugin list failed: {result.stderr.strip()}")
    return _installed_plugins(vendor, result.stdout)


def _vendors(raw: str) -> tuple[str, ...]:
    if raw == "all":
        return VENDORS
    if raw not in VENDORS:
        raise WorkbenchError(f"unsupported vendor: {raw}")
    return (raw,)

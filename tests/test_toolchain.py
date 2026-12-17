"""Keep the maintained runtime and quality checks consistent."""

import json
import os
import re
import subprocess
from pathlib import Path

import yaml


def test_dependency_proposals_cover_all_lockfiles_and_keep_runtime_separate():
    root = Path(__file__).resolve().parents[1]
    updates = yaml.safe_load((root / ".github/dependabot.yml").read_text())["updates"]
    expected = {
        ("github-actions", "/"),
        ("uv", "/"),
        ("npm", "/"),
        ("npm", "/agents/shared/sandbox"),
    }
    assert {(u["package-ecosystem"], u["directory"]) for u in updates} == expected
    for update in updates:
        assert update["schedule"]["interval"] == "weekly"
        assert update["cooldown"]["default-days"] >= 7
        assert "ignore" not in update
        for group in update.get("groups", {}).values():
            assert update["directory"] == "/"
            assert group["dependency-type"] == "development"
            assert group["update-types"] == ["patch"]


def test_biome_review_only_receives_dedicated_patch_proposals():
    github = Path(__file__).resolve().parents[1] / ".github"
    updates = yaml.safe_load((github / "dependabot.yml").read_text())["updates"]
    root = next(u for u in updates if u["package-ecosystem"] == "npm" and u["directory"] == "/")
    assert root["cooldown"]["default-days"] >= 14
    groups = root["groups"]
    assert next(iter(groups)) == "biome-patch"
    assert groups["biome-patch"] == {
        "patterns": ["@biomejs/biome"],
        "dependency-type": "development",
        "update-types": ["patch"],
    }
    assert groups["node-tooling"]["exclude-patterns"] == ["@biomejs/biome"]
    workflow = yaml.safe_load((github / "workflows/patch-review.yml").read_text())
    trigger = workflow["jobs"]["prove"]["if"]
    assert (
        "startsWith(github.event.workflow_run.head_branch, 'dependabot/npm_and_yarn/biome-patch-')"
        in trigger
    )
    assert "node-tooling-" not in trigger


def test_pr_dependency_review_is_unprivileged_and_precedes_installation():
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/ci.yml").read_text())
    assert workflow["permissions"] == {"contents": "read"}
    jobs = workflow["jobs"]
    guard = jobs["dependency-review"]
    assert not guard.get("permissions")
    origin, checkout, review = guard["steps"]
    assert origin["run"] == "exit 1"
    assert "github.event.pull_request.head.repo.id != github.event.repository.id" in origin["if"]
    assert "github.event.pull_request.user.id != github.event.repository.owner.id" in origin["if"]
    assert "github.event.pull_request.user.id != 49699333" in origin["if"]
    assert jobs["gitleaks"]["steps"][0]["with"]["persist-credentials"] is False
    assert jobs["gitleaks"]["needs"] == "dependency-review"
    assert "needs.dependency-review.result == 'success'" in jobs["gitleaks"]["if"]
    assert checkout["with"]["persist-credentials"] is False
    assert re.fullmatch(r"actions/dependency-review-action@[0-9a-f]{40}", review["uses"])
    assert review["with"]["fail-on-severity"] == "low"
    assert review["with"]["fail-on-scopes"] == "runtime, development, unknown"
    for job in ("check", "audit", "native-canary"):
        assert jobs[job]["needs"] == "dependency-review"
        assert "needs.dependency-review.result == 'success'" in jobs[job]["if"]
        assert jobs[job]["steps"][0]["with"]["persist-credentials"] is False


def test_development_toolchain_uses_node_and_pnpm():
    root = Path(__file__).resolve().parents[1]
    package = json.loads((root / "package.json").read_text())
    assert package["packageManager"].startswith("pnpm@")
    assert package["engines"]["node"] == ">=26.12.1 <27"
    active = [
        root / "justfile",
        root / ".github/workflows/ci.yml",
        *root.glob("tests/pi-*.test.ts"),
    ]
    for path in active:
        assert not re.search(r"\b(?:bun(?:x|:test)?|deno)\b", path.read_text(), re.IGNORECASE), path
    assert not list(root.glob("bun.lock*"))
    assert not list(root.glob("deno.*"))


def test_ci_and_setup_docs_use_the_patched_node_runtime():
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/ci.yml").read_text())
    node_versions = {
        job_name: step["with"]["node-version"]
        for job_name, job in workflow["jobs"].items()
        for step in job["steps"]
        if step.get("uses", "").startswith("actions/setup-node@")
    }
    assert node_versions == {
        "check": "26.12.1",
        "native-canary": "26.12.1",
        "audit": "26.12.1",
    }
    assert "[Node 26.12.1 or newer within Node 26]" in (root / "README.md").read_text()


def test_typescript_lint_checks_promises_and_accepts_awaited_work(tmp_path):
    root = Path(__file__).resolve().parents[1]
    (tmp_path / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"target": "ES2022", "module": "ESNext", "strict": True}})
    )
    source = tmp_path / "promises.ts"
    command = [
        "pnpm",
        "exec",
        "oxlint",
        "--config",
        str(root / ".oxlintrc.json"),
        "--tsconfig",
        str(tmp_path / "tsconfig.json"),
        "--format=json",
        str(source),
    ]
    source.write_text(
        "export async function save(): Promise<boolean> { return true; }\n"
        "save();\nif (save()) { console.log('saved'); }\n"
    )
    broken = subprocess.run(command, cwd=root, capture_output=True, text=True)
    assert broken.returncode == 1, broken.stderr
    codes = {diagnostic["code"] for diagnostic in json.loads(broken.stdout)["diagnostics"]}
    assert codes == {"typescript(no-floating-promises)", "typescript(no-misused-promises)"}
    source.write_text(
        "export async function save(): Promise<boolean> { return true; }\n"
        "if (await save()) { console.log('saved'); }\n"
    )
    valid = subprocess.run(command, cwd=root, capture_output=True, text=True)
    assert valid.returncode == 0, valid.stdout + valid.stderr


def test_documented_pi_and_browser_versions_match_managed_pins():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/ci.yml").read_text()
    pi_versions = set(re.findall(r"@earendil-works/pi-coding-agent@(\d+\.\d+\.\d+)", workflow))
    assert len(pi_versions) == 1
    pi_version = pi_versions.pop()
    for path in (
        root / "docs/agents/pi/README.md",
        root / "agents/skills/pi-guide/references/tutorial.md",
    ):
        assert f"Pi {pi_version}" in path.read_text(), path

    settings = json.loads((root / "agents/pi/settings.json").read_text())
    browser_pin = next(
        package
        for package in settings["packages"]
        if package.startswith("npm:pi-agent-browser-native@")
    )
    browser_version = browser_pin.rsplit("@", 1)[1]
    for path in (root / "docs/agents/pi/README.md", root / "docs/agents/pi/decisions.md"):
        assert f"pi-agent-browser-native` {browser_version}" in path.read_text(), path


def test_audit_runs_all_locked_dependency_surfaces(tmp_path):
    root = Path(__file__).resolve().parents[1]
    commands = tmp_path / "commands"
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for name in ("uv", "pnpm", "npm"):
        binary = binaries / name
        binary.write_text(f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> "$AUDIT_LOG"\n')
        binary.chmod(0o755)
    subprocess.run(
        ["just", "audit"],
        cwd=root,
        env={**os.environ, "PATH": f"{binaries}:{os.environ['PATH']}", "AUDIT_LOG": str(commands)},
        check=True,
        capture_output=True,
    )
    assert commands.read_text().splitlines() == [
        "uv run --locked pip-audit --cache-dir tmp/pip-audit-cache",
        "pnpm audit",
        "uv run --locked python -m workbench.native_dependencies",
    ]


def test_ci_uses_the_shared_audit_recipe_with_pnpm_available():
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/ci.yml").read_text())
    steps = workflow["jobs"]["audit"]["steps"]
    assert any(step.get("uses", "").startswith("pnpm/action-setup@") for step in steps)
    assert [step["run"] for step in steps if "run" in step] == ["just audit"]

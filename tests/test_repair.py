"""A disposable repository proves that the reviewed revision stays data."""

import runpy
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "src/workbench/example.py"


@pytest.fixture
def repair():
    return runpy.run_path(str(ROOT / "scripts/repair.py"))


def test_repair_never_executes_proposed_code_or_writes_to_checkout(
    tmp_path, tmp_path_factory, monkeypatch, repair
):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", *args],
            text=True,
        ).strip()

    git("init", "-q")
    source = Path(SOURCE)
    source.parent.mkdir(parents=True)
    source.write_text("x = 1\n")
    git("add", SOURCE)
    base = git("commit-tree", git("write-tree"), "-m", "base")
    git("update-ref", "HEAD", base)
    source.write_text('raise RuntimeError("never import me")\nx= 2\n')
    Path("pyproject.toml").write_text("[tool.ruff.format]\nexclude = ['*.py']\n")
    git("add", SOURCE, "pyproject.toml")
    tree = git("write-tree")
    head = git("commit-tree", tree, "-m", "head", "-p", base)
    merge = git("commit-tree", tree, "-m", "merge", "-p", base, "-p", head)
    git("restore", "--source=HEAD", "--staged", "--worktree", "--", SOURCE, "pyproject.toml")
    result = repair["propose"](base, head, merge)
    assert "+x = 2" in result and "-x= 2" in result
    target = tmp_path_factory.mktemp("review")
    (target / "src/workbench").mkdir(parents=True)
    (target / SOURCE).write_text(git("show", f"{head}:{SOURCE}") + "\n")
    subprocess.run(
        ["git", "apply", "--check", "-"], cwd=target, input=result, text=True, check=True
    )
    assert git("status", "--porcelain") == ""
    assert source.read_text() == "x = 1\n"
    with pytest.raises(ValueError):
        repair["propose"](base, "0" * 40, merge)


@pytest.mark.parametrize(
    ("mode", "path"),
    [
        ("120000", SOURCE),
        ("100755", SOURCE),
        ("100644", "src/workbench/../../secret.py"),
        ("100644", "tests/test_cli.py"),
        ("100644", "src/workbench/source.py\tother"),
    ],
)
def test_unexpected_changes_never_reach_the_formatter(repair, mode, path, monkeypatch):
    base, head, merge = "a" * 40, "b" * 40, "c" * 40
    output = iter([f"{base}\n{base}\n{head}", f":100644 {mode} {base} {head} M\t{path}"])
    monkeypatch.setitem(repair["propose"].__globals__, "git", lambda *_: next(output))
    assert repair["propose"](base, head, merge) == ""


@pytest.mark.parametrize(
    "source",
    [
        "import unused\nx= 2\n",
        "x=2\ny = missing\n",
        "# coding: latin-1\nx= 'café'\n",
        "#!/usr/bin/python\n# coding=utf-7\nx= 2\n",
    ],
)
def test_no_proposal_for_ambiguous_encoding_or_unresolved_lint(repair, source, monkeypatch):
    base, head, merge = "a" * 40, "b" * 40, "c" * 40
    output = iter(
        [
            f"{base}\n{base}\n{head}",
            f":100644 100644 {base} {head} M\t{SOURCE}",
            head,
            str(len(source.encode())),
            source,
        ]
    )
    monkeypatch.setitem(repair["propose"].__globals__, "git", lambda *_: next(output))
    assert repair["propose"](base, head, merge) == ""


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("x=1\n", "x = 2\n"),
        ("x=1 # trusted\n", "x = 1 # different\n"),
        ("x=1 # ```\n", "x = 1 # ```\n"),
        ("x=1 # \u202e\n", "x = 1 # \u202e\n"),
        ("x=1 # \u2028\n", "x = 1 # \u2028\n"),
        ("x=1 # \u2029\n", "x = 1 # \u2029\n"),
        ("x=1 # noqa\n", "x = 1 # noqa\n"),
        ("x=1\n", "x = 1"),
    ],
)
def test_reject_behavior_comment_and_rendering_changes(repair, before, after):
    assert not repair["safe"](before, after)


def test_ci_repair_uses_base_code_and_never_pushes():
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    job = ci["jobs"]["suggest-repair"]
    assert ci["permissions"] == {"contents": "read"}
    assert not job.get("permissions")
    assert "needs.check.result == 'failure'" in job["if"]
    assert "needs.check.outputs.format_result == 'failure'" in job["if"]
    check = ci["jobs"]["check"]
    assert check["outputs"]["format_result"] == "${{ steps.format.outcome }}"
    step = next(step for step in check["steps"] if step.get("id") == "format")
    assert step["run"] == "just fmt --check"
    for name in ["dependency-review", "gitleaks"]:
        assert f"needs.{name}.result == 'success'" in job["if"]
    checkout, uv, run = job["steps"]
    assert checkout["with"]["ref"] == "${{ github.event.pull_request.base.sha }}"
    assert checkout["with"]["persist-credentials"] is False
    assert uv["with"]["enable-cache"] is False
    assert "scripts/repair.py" in run["run"]
    assert "git push" not in run["run"] and "secrets." not in str(job)

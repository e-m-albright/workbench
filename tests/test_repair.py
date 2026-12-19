"""A disposable repository proves that the reviewed revision stays data."""

import difflib
import runpy
import shlex
import subprocess
import sys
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
    checkout, uv, run, rehearsal = job["steps"]
    assert "git push" not in rehearsal["run"]
    assert checkout["with"]["ref"] == "${{ github.event.pull_request.base.sha }}"
    assert checkout["with"]["persist-credentials"] is False
    assert uv["with"]["enable-cache"] is False
    assert "scripts/repair.py" in run["run"]
    assert "git push" not in run["run"] and "secrets." not in str(job)


@pytest.fixture
def revision(tmp_path, monkeypatch):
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

    def proposal(text, extra=None, *, stale=False, alternate=False):
        source.write_text(text)
        git("add", SOURCE)
        if extra:
            Path(extra).write_text("untrusted = true\n")
            git("add", extra)
        tree = git("write-tree")
        parent = git("commit-tree", tree, "-m", "previous", "-p", base) if stale else base
        head = git("commit-tree", tree, "-m", "head", "-p", parent)
        if alternate:
            Path("other").write_text("not in PR")
            git("add", "other")
            tree = git("write-tree")
        merge = git("commit-tree", tree, "-m", "merge", "-p", base, "-p", head)
        git("restore", "--source=HEAD", "--staged", "--worktree", "--", ".")
        return base, head, merge

    return git, proposal


def test_prepare_applies_to_exact_pr_and_preserves_unrelated_index(repair, revision):
    git, proposal = revision
    text = 'raise RuntimeError("never import")\nx= 2\n'
    base, head, merge = proposal(text)
    Path("unrelated").write_text("owned by someone else")
    git("add", "unrelated")
    Path(SOURCE).write_text("unsaved edit")
    before = git("write-tree")
    refs = git("show-ref")
    result = repair["prepare"](base, head, merge)
    assert result and result == repair["prepare"](base, head, merge)
    assert git("cat-file", "-t", result) == "tree"
    assert git("show", f"{result}:{SOURCE}") == 'raise RuntimeError("never import")\nx = 2'
    assert git("diff-tree", "-r", "--name-only", head, result) == SOURCE
    assert git("write-tree") == before and git("show-ref") == refs
    assert Path(SOURCE).read_text() == "unsaved edit"
    assert git("show", f"{head}:{SOURCE}") == text.strip()


@pytest.mark.parametrize(
    ("source", "extra", "stale", "alternate"),
    [
        ("x= 2\n", "pyproject.toml", False, False),
        ("x= 2\n", "other.txt", False, False),
        ("x= 2\n", None, True, False),
        ("x= 2\n", None, False, True),
        ("x = 2\n", None, False, False),
        ("x= 'word'\n", None, False, False),
        ("x=1; y=2\n", None, False, False),
        ("x=2 # noqa\n", None, False, False),
        ("x= unknown\n", None, False, False),
    ],
)
def test_prepare_holds_mixed_or_non_spacing_repairs(
    repair, revision, source, extra, stale, alternate
):
    git, proposal = revision
    args = proposal(source, extra, stale=stale, alternate=alternate)
    assert not repair["prepare"](*args)
    assert git("status", "--porcelain") == ""


def test_prepare_rechecks_applied_bytes(repair, revision, monkeypatch):
    git, proposal = revision
    args = proposal("x= 2\n")
    original = difflib.unified_diff

    def corrupt(*args):
        for line in original(*args):
            yield line.replace("+x = 2", "+x = 3")

    monkeypatch.setattr(difflib, "unified_diff", corrupt)
    with pytest.raises(ValueError, match="applied"):
        repair["prepare"](*args)
    assert git("status", "--porcelain") == ""


def test_ci_prepares_only_owner_proposals():
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    step = ci["jobs"]["suggest-repair"]["steps"][-1]
    assert "github.event.pull_request.user.id == github.event.repository.owner.id" in step["if"]
    assert "github.event.pull_request.head.repo.id == github.event.repository.id" in step["if"]
    assert "--stage" in step["run"]
    assert "GITHUB_STEP_SUMMARY" in step["run"]
    assert "secrets." not in str(step)


def test_prepare_checks_file_modes_after_apply(repair, revision, monkeypatch):
    git, proposal = revision
    args = proposal("x= 2\n")
    original = difflib.unified_diff

    def corrupt(*args):
        yield f"diff --git a/{SOURCE} b/{SOURCE}\nold mode 100644\nnew mode 100755\n"
        yield from original(*args)

    monkeypatch.setattr(difflib, "unified_diff", corrupt)
    with pytest.raises(ValueError, match="applied"):
        repair["prepare"](*args)
    assert git("status", "--porcelain") == ""


def test_prepare_cli_in_shallow_ci_checkout(revision, tmp_path_factory, monkeypatch):
    git, proposal = revision
    base, head, merge = proposal("x= 2\n")
    git("update-ref", "refs/pull/1/merge", merge)
    clone = tmp_path_factory.mktemp("shallow")
    git("clone", "--depth=1", "--no-tags", Path.cwd().as_uri(), str(clone))
    monkeypatch.chdir(clone)
    git("fetch", "--depth=2", "--no-tags", "--no-recurse-submodules", "origin", "refs/pull/1/merge")
    assert git("rev-parse", "--is-shallow-repository") == "true"
    assert git("rev-parse", "FETCH_HEAD") == merge
    output = subprocess.check_output(
        [sys.executable, "-I", str(ROOT / "scripts/repair.py"), "--prepare", base, head, merge],
        text=True,
    )
    assert "Verified spacing repair" in output and head in output
    tree = output.split("`")[3]
    assert git("show", f"{tree}:{SOURCE}") == "x = 2"
    assert git("status", "--porcelain") == ""


def test_stage_creates_only_verified_child_and_never_moves_author_branch(repair, revision):
    git, proposal = revision
    base, head, merge = proposal('raise RuntimeError("never import")\nx= 2\n')
    track(git, base, head, merge)
    Path(SOURCE).write_text("unsaved work")
    Path("elsewhere").write_text("staged work")
    git("add", "elsewhere")
    original = git("write-tree")
    child = repair["stage"]("17", base, head, merge)
    assert git("rev-parse", f"refs/heads/repair/17-{head}") == child
    assert git("rev-parse", "HEAD") == base
    assert git("rev-parse", "refs/pull/17/head") == head
    assert git("show", "-s", "--format=%P", child) == head
    assert git("diff-tree", "--name-only", "-r", head, child) == SOURCE
    assert git("show", f"{child}:{SOURCE}") == 'raise RuntimeError("never import")\nx = 2'
    assert git("write-tree") == original and Path(SOURCE).read_text() == "unsaved work"
    assert repair["stage"]("17", base, head, merge) == child


def track(git, base, head, merge):
    git("update-ref", "refs/remotes/origin/main", base)
    git("update-ref", "refs/pull/17/head", head)
    git("update-ref", "refs/pull/17/merge", merge)


@pytest.mark.parametrize(
    "moved", ["refs/remotes/origin/main", "refs/pull/17/head", "refs/pull/17/merge", "HEAD"]
)
def test_stage_rejects_moving_target_even_after_verification(repair, revision, moved, monkeypatch):
    git, proposal = revision
    args = proposal("x= 2\n")
    track(git, *args)
    prepare = repair["prepare"]

    def race(*args):
        tree = prepare(*args)
        git("update-ref", moved, args[2] if moved != "refs/pull/17/merge" else args[0])
        return tree

    monkeypatch.setitem(repair["stage"].__globals__, "prepare", race)
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        repair["stage"]("17", *args)
    assert not git("branch", "--list", "repair/*")


@pytest.mark.parametrize("wrong", ["parent", "tree", "extra", "mode", "message"])
def test_stage_refuses_existing_lookalikes(repair, revision, wrong):
    git, proposal = revision
    base, head, merge = proposal("x= 2\n")
    track(git, base, head, merge)
    child = repair["stage"]("17", base, head, merge)
    git("read-tree", child)
    if wrong == "extra":
        Path("extra").write_text("extra")
        git("add", "extra")
    if wrong == "mode":
        git("update-index", "--chmod=+x", SOURCE)
    tree = git("write-tree") if wrong != "tree" else git("rev-parse", head + "^{tree}")
    message = git("show", "-s", "--format=%B", child) if wrong != "message" else "unrelated"
    other = git("commit-tree", tree, "-p", base if wrong == "parent" else head, "-m", message)
    ref = f"refs/heads/repair/17-{head}"
    git("update-ref", ref, other)
    with pytest.raises(ValueError):
        repair["stage"]("17", base, head, merge)
    assert git("rev-parse", ref) == other


def test_stage_refuses_invalid_or_empty_proposals(repair, revision):
    git, proposal = revision
    args = proposal("x= 1\n")
    track(git, *args)
    with pytest.raises(ValueError):
        repair["stage"]("17\ncreate refs/heads/elsewhere", *args)
    assert repair["stage"]("17", *args) is None
    assert not git("branch", "--list", "repair/*")


def test_stage_is_reproducible_from_ci_fetch(revision, tmp_path_factory, monkeypatch):
    git, proposal = revision
    base, head, merge = proposal("x= 2\n")
    git("update-ref", "refs/heads/main", base)
    track(git, base, head, merge)
    remote = Path.cwd().as_uri()
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    fetch = ci["jobs"]["suggest-repair"]["steps"][-2]["run"].split("uv run")[0]
    assert "refs/remotes/origin/main" in fetch and "refs/pull/$PR_NUMBER/head" in fetch
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    candidates = []
    for i in range(2):
        clone = tmp_path_factory.mktemp("replica")
        git("clone", "--branch=main", "--depth=1", "--no-tags", remote, str(clone))
        monkeypatch.chdir(clone)
        git("switch", "--detach", base)
        command = fetch.split("test ", 1)[0].replace("\\\n", " ").replace("$PR_NUMBER", "17")
        args = shlex.split(command)
        assert args[:2] == ["git", "fetch"]
        git(*args[1:])
        assert git("rev-parse", "refs/pull/17/merge") == merge
        monkeypatch.setenv("GIT_AUTHOR_NAME", f"local user {i}")
        subprocess.run(
            [
                sys.executable,
                "-I",
                str(ROOT / "scripts/repair.py"),
                "--stage",
                "17",
                base,
                head,
                merge,
            ],
            check=True,
        )
        child = git("rev-parse", f"refs/heads/repair/17-{head}")
        candidates.append(child)
        assert git("show", f"{child}:{SOURCE}") == "x = 2"
        assert git("status", "--porcelain") == ""
        assert git("rev-parse", "HEAD") == base
        assert git("ls-remote", "origin", "refs/heads/repair/*") == ""
    assert candidates[0] == candidates[1]

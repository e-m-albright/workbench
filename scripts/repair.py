"""Suggest a bounded Python format patch using only the base revision's tools."""

import ast
import difflib
import io
import os
import re
import subprocess
import sys
import tempfile
import tokenize
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 128 * 1024


def git(*args, index=None, stdin=None):
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1")
    if index:
        env["GIT_INDEX_FILE"] = index
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        env=env,
        input=stdin,
        stderr=subprocess.DEVNULL,
        timeout=10,
    ).decode()


def signature(source):
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    comments = [token.string for token in tokens if token.type == tokenize.COMMENT]
    return ast.dump(ast.parse(source, type_comments=True)), comments


def safe(before, after):
    for text in (before, after):
        if tokenize.detect_encoding(io.BytesIO(text.encode()).readline)[0] != "utf-8":
            return False
        # splitlines treats Unicode separators as newlines. Git patches do not.
        if not text.endswith("\n") or any(x in text for x in ("```", "\u2028", "\u2029")):
            return False
        if any(ch not in "\n\t" and unicodedata.category(ch).startswith("C") for ch in text):
            return False
        if re.search(r"#.*(?:noqa|type:|pyright:|fmt:|pragma:|ruff:|nosec)", text, re.I):
            return False
    return signature(before) == signature(after)


def ruff(path, source, *action):
    return subprocess.run(
        [
            str(ROOT / ".venv/bin/ruff"),
            *action,
            "--no-cache",
            "--config",
            str(ROOT / "pyproject.toml"),
            "--stdin-filename",
            path,
            "-",
        ],
        cwd=ROOT,
        input=source.encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
    )


def propose(base, head, merge, *, expected=None):
    if not all(re.fullmatch("[0-9a-f]{40}", x) for x in (base, head, merge)):
        raise ValueError("Invalid revision")
    if git("rev-parse", "HEAD", merge + "^1", merge + "^2").split() != [base, base, head]:
        raise ValueError("Revision changed")
    # No checkout of the pull request. Only regular, modified source blobs qualify.
    raw = git(
        "diff-tree",
        "--no-renames",
        "--no-abbrev",
        "--raw",
        "-r",
        base,
        merge,
        "--",
        "src/workbench",
    )
    if len(raw.splitlines()) > 4:
        return ""
    patch = ""
    for change in raw.splitlines():
        match = re.fullmatch(
            r":100644 100644 [0-9a-f]{40} ([0-9a-f]{40}) M\t(src/workbench/[\w/]+\.py)",
            change,
            re.ASCII,
        )
        if not match:
            return ""
        blob, path = match.groups()
        if git("rev-parse", f"{head}:{path}").strip() != blob:
            return ""
        if int(git("cat-file", "-s", blob)) > LIMIT:
            return ""
        before = git("cat-file", "blob", blob)
        formatted = ruff(path, before, "format")
        if formatted.returncode:
            return ""
        after = formatted.stdout.decode()
        if ruff(path, after, "check", "--no-fix").returncode:
            return ""
        if before == after:
            continue
        if not safe(before, after) or ruff(path, after, "format", "--check").returncode:
            return ""
        if expected is not None:
            if not same_tokens(before, after):
                return ""
            expected[path] = after
        patch += "".join(
            difflib.unified_diff(
                before.splitlines(True), after.splitlines(True), "a/" + path, "b/" + path
            )
        )
    if len(patch.encode()) > 12000 or len(patch.splitlines()) > 120:
        return ""
    return patch


def same_tokens(before, after):
    """Only whitespace between tokens can change. Keep strings and line numbers."""

    def layout(source):
        return [
            (t.type, t.string, t.start[0], t.end[0])
            for t in tokenize.generate_tokens(io.StringIO(source).readline)
        ]

    return layout(before) == layout(after)


def prepare(base, head, merge):
    """Build a candidate tree for one current revision without checking it out."""
    expected = {}
    patch = propose(base, head, merge, expected=expected)
    if not patch:
        return None
    # The CI fetch is shallow. Read the parent from the commit object itself.
    if int(git("cat-file", "-s", head)) > LIMIT:
        return None
    headers = git("cat-file", "commit", head).partition("\n\n")[0].split("\n")
    if [line for line in headers if line.startswith("parent ")] != ["parent " + base]:
        return None
    if git("rev-parse", head + "^{tree}") != git("rev-parse", merge + "^{tree}"):
        return None

    # Every changed path must need and pass the narrow correction. In particular
    # a change to the tools, workflow, tests or dependencies stops preparation.
    def paths(old, new):
        return git("diff-tree", "--no-renames", "--name-only", "-r", old, new).splitlines()

    if paths(base, head) != list(expected):
        return None
    with tempfile.TemporaryDirectory() as directory:
        index = str(Path(directory) / "index")
        git("read-tree", head, index=index)
        git("apply", "--cached", "--whitespace=error-all", "-", index=index, stdin=patch.encode())
        tree = git("write-tree", index=index).strip()
    if paths(head, tree) != list(expected) or any(
        not git("ls-tree", tree, "--", path).startswith("100644 blob ")
        or git("cat-file", "blob", f"{tree}:{path}") != content
        for path, content in expected.items()
    ):
        raise ValueError("Unexpected applied repair")
    return tree


def stage(number, base, head, merge):
    """Keep an exact repair in the local clone. Never move a pre-existing branch."""
    if not re.fullmatch("[1-9][0-9]{0,8}", number):
        raise ValueError("Invalid pull request")
    tree = prepare(base, head, merge)
    if not tree or tree == git("rev-parse", base + "^{tree}").strip():
        return None

    # Fixed identity and the trusted base timestamp keep an interrupted handoff
    # reproducible. This local candidate is neither signed nor a CI attestation.
    timestamp = git("show", "-s", "--format=%ct", base).strip()
    if not re.fullmatch("[0-9]{1,12}", timestamp):
        raise ValueError("Invalid base timestamp")
    identity = f"Spacing rehearsal <repair@example.invalid> {timestamp} +0000"
    content = (
        f"tree {tree}\nparent {head}\nauthor {identity}\ncommitter {identity}\n\n"
        f"Correct Python spacing for #{number}\n"
    )
    child = git("hash-object", "-t", "commit", "-w", "--stdin", stdin=content.encode()).strip()
    if git("cat-file", "commit", child) != content:
        raise ValueError("Unexpected repair commit")

    ref = f"refs/heads/repair/{number}-{head}"
    existing = git("for-each-ref", "--format=%(refname) %(objectname) %(symref)", ref)
    if existing and existing != f"{ref} {child} \n":
        raise ValueError("Repair branch already occupied")
    # Keep the revision checks and the create in the same locked transaction.
    # A retry verifies the original ref. It never advances or replaces it.
    transaction = (
        f"verify HEAD {base}\n"
        f"verify refs/remotes/origin/main {base}\n"
        f"verify refs/pull/{number}/head {head}\n"
        f"verify refs/pull/{number}/merge {merge}\n"
        f"{'verify' if existing else 'create'} {ref} {child}\n"
    )
    git("update-ref", "--no-deref", "--stdin", stdin=transaction.encode())
    return child


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--stage"]:
            if len(sys.argv) != 6:
                raise ValueError("Expected PR number, base, head and merge")
            candidate = stage(*sys.argv[2:])
            if candidate:
                print(f"Local repair/{sys.argv[2]}-{sys.argv[4]} at {candidate}. Full CI required.")
            else:
                print("No isolated spacing repair qualified for staging.")
            sys.exit(0)
        if sys.argv[1:2] == ["--prepare"]:
            candidate = prepare(*sys.argv[2:])
            if candidate:
                print(
                    f"Verified spacing repair for `{sys.argv[3]}` in temporary Git tree "
                    f"`{candidate}`. Full CI still required."
                )
            else:
                print("No isolated spacing repair qualified for preparation.")
            sys.exit(0)
        suggestion = propose(*sys.argv[1:])
    except (
        ValueError,
        SyntaxError,
        RecursionError,
        tokenize.TokenError,
        subprocess.SubprocessError,
    ):
        sys.exit("Could not verify this revision. Review the failure manually.")
    if suggestion:
        print(f"### Suggested formatting for `{sys.argv[2]}`\n")
        print("Review before applying. CI still needs to pass.\n")
        print("```diff\n" + suggestion + "```")
    else:
        print("No eligible formatting repair. Review the original check.")

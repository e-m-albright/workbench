"""Suggest a bounded Python format patch using only the base revision's tools."""

import ast
import difflib
import io
import re
import subprocess
import sys
import tokenize
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 128 * 1024


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL, timeout=10).decode()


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


def propose(base, head, merge):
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
        patch += "".join(
            difflib.unified_diff(
                before.splitlines(True), after.splitlines(True), "a/" + path, "b/" + path
            )
        )
    if len(patch.encode()) > 12000 or len(patch.splitlines()) > 120:
        return ""
    return patch


if __name__ == "__main__":
    try:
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

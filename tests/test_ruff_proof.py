"""Synthetic release records and file contents. No package downloads or installations."""

import hashlib
import json
import runpy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

verify = runpy.run_path(str(Path(__file__).parents[1] / "scripts/ruff_proof.py"))["verify"]
NOW = datetime(2026, 1, 20, 12, 0, 0, 123456, tzinfo=UTC)
OLD, NEW = "1.2.9", "1.2.10"
MANIFEST = (
    b'[project]\nname = "fixture"\ndependencies = []\n[dependency-groups]\ndev = ["ruff>=1"]\n'
)
SUFFIXES = [".tar.gz", "-py3-none-linux_arm64.whl", "-py3-none-win_amd64.whl"]


def artifact(version, suffix):
    filename = "ruff-" + version + suffix
    sha = hashlib.sha256(filename.encode()).hexdigest()
    return {
        "filename": filename,
        "url": f"https://files.pythonhosted.org/packages/ab/cd/{sha[:60]}/{filename}",
        "digests": {"sha256": sha},
        "packagetype": "sdist" if suffix == ".tar.gz" else "bdist_wheel",
        "size": 1234,
        "yanked": False,
        "upload_time_iso_8601": "2026-01-06T12:00:00.123456Z",
    }


def files(version, suffixes=SUFFIXES):
    lines = [
        "version = 1",
        "",
        "[[package]]",
        'name = "ruff"',
        f'version = "{version}"',
        'source = { registry = "https://pypi.org/simple" }',
    ]
    for suffix in suffixes:
        obj = artifact(version, suffix)
        entry = (
            f'{{ url = "{obj["url"]}", hash = "sha256:{obj["digests"]["sha256"]}", '
            'size = 1234, upload-time = "2026-01-06T12:00:00.123Z" }'
        )
        if suffix == ".tar.gz":
            lines += ["sdist = " + entry, "wheels = ["]
        else:
            lines.append("    " + entry + ",")
    lines += ["]", "", "[[package]]", 'name = "unrelated"', 'version = "1.0.0"', ""]
    return {"pyproject.toml": MANIFEST, "uv.lock": "\n".join(lines).encode()}


@pytest.fixture
def release():
    return {
        "info": {"name": "ruff", "version": NEW, "yanked": False, "requires_dist": None},
        "urls": [artifact(NEW, suffix) for suffix in reversed(SUFFIXES)],
        "vulnerabilities": [],
    }


def test_ruff_patch_reproduces_lock_without_authorizing_it(release):
    assert verify(files(OLD), files(NEW), json.dumps(release).encode(), now=NOW) == {
        "development_tool": "ruff",
        "from": OLD,
        "to": NEW,
        "artifact_count": 3,
        "age_days_minimum": 14,
        "publisher_verified": False,
    }
    with pytest.raises(ValueError, match="Ruff"):
        verify(
            files(OLD),
            files(NEW),
            json.dumps(release).encode(),
            now=NOW - timedelta(microseconds=1),
        )


@pytest.mark.parametrize("version", ["1.2.8", "1.2.9", "1.2.11", "1.3.0", "1.2.010", "1.2.10rc1"])
def test_only_next_stable_patch(version, release):
    release["info"]["version"] = version
    release["urls"] = [artifact(version, suffix) for suffix in SUFFIXES]
    with pytest.raises(ValueError, match="Ruff"):
        verify(files(OLD), files(version), json.dumps(release).encode(), now=NOW)


def test_age_needs_a_timezone(release):
    with pytest.raises(ValueError, match="Ruff"):
        verify(files(OLD), files(NEW), json.dumps(release).encode(), now=NOW.replace(tzinfo=None))


@pytest.mark.parametrize("dev", [b"ruff>=.", b"ruff>=1", b'ruff>=1", "Ruff==1.2.9'])
def test_cannot_claim_a_runtime_or_ambiguous_update_is_development_only(dev, release):
    before, after = files(OLD), files(NEW)
    manifest = MANIFEST.replace(b"ruff>=1", dev)
    if dev == b"ruff>=1":
        manifest = manifest.replace(b"[]", b'"ruff"')
    before["pyproject.toml"] = after["pyproject.toml"] = manifest
    with pytest.raises(ValueError, match="Ruff"):
        verify(before, after, json.dumps(release).encode(), now=NOW)


@pytest.mark.parametrize(
    "case",
    [
        "extra",
        "manifest",
        "runtime",
        "wrong-index",
        "other-package",
        "missing-file",
        "hash",
        "duplicate",
        "extra-wheel",
        "missing-wheel",
        "metadata",
        "invalid-lock",
    ],
)
def test_reject_mixed_or_incomplete_edit(case, release):
    before, after = files(OLD), files(NEW)
    if case == "extra":
        after["other"] = b""
    elif case == "manifest":
        after["pyproject.toml"] = MANIFEST.replace(b">=1", b">=1.2.10")
    elif case == "runtime":
        before["pyproject.toml"] = after["pyproject.toml"] = MANIFEST.replace(b"[]", b'["Ruff"]')
    elif case == "wrong-index":
        after["uv.lock"] = after["uv.lock"].replace(b"pypi.org", b"example.invalid")
    elif case == "other-package":
        after["uv.lock"] = after["uv.lock"].replace(b"1.0.0", b"1.0.1")
    elif case == "missing-file":
        del before["pyproject.toml"]
    elif case == "hash":
        after["uv.lock"] = after["uv.lock"].replace(b"sha256:", b"sha256:0", 1)
    elif case == "duplicate":
        after["uv.lock"] += b'\n[[package]]\nname = "ruff"\n'
    elif case in {"extra-wheel", "missing-wheel"}:
        suffixes = (
            SUFFIXES[:-1] if case == "missing-wheel" else [*SUFFIXES, "-py3-none-win_arm64.whl"]
        )
        after = files(NEW, suffixes)
        release["urls"] = [artifact(NEW, suffix) for suffix in suffixes]
    elif case == "metadata":
        after["uv.lock"] += b"# unexpected edit\n"
    elif case == "invalid-lock":
        before["uv.lock"] = b"\xff"
    with pytest.raises(ValueError, match="Ruff"):
        verify(before, after, json.dumps(release).encode(), now=NOW)


@pytest.mark.parametrize(
    "case",
    [
        "bad-name",
        "source",
        "release-yanked",
        "artifact-yanked",
        "size",
        "digest",
        "missing",
        "extra",
        "missing-time",
        "recent",
        "future",
        "dependencies",
        "advisory",
        "malformed",
        "duplicate-key",
        "unavailable",
        "missing-advisories",
    ],
)
def test_incomplete_or_contradictory_registry_records_hold(case, release):
    obj = release["urls"][0]
    if case == "bad-name":
        release["info"]["name"] = "different"
    elif case == "source":
        obj["url"] = obj["url"].replace("files.pythonhosted.org", "example.invalid")
    elif case == "release-yanked":
        release["info"]["yanked"] = True
    elif case == "artifact-yanked":
        obj["yanked"] = True
    elif case == "size":
        obj["size"] = True
    elif case == "digest":
        obj["digests"]["sha256"] = "b" * 64
    elif case == "missing":
        release["urls"].pop()
    elif case == "extra":
        release["urls"].append(obj)
    elif case == "missing-time":
        del obj["upload_time_iso_8601"]
    elif case == "recent":
        obj["upload_time_iso_8601"] = "2026-01-06T12:00:00.123457Z"
    elif case == "future":
        obj["upload_time_iso_8601"] = "2027-01-01T00:00:00Z"
    elif case == "dependencies":
        release["info"]["requires_dist"] = ["surprise"]
    elif case == "advisory":
        release["vulnerabilities"] = [{"id": "x"}]
    elif case == "missing-advisories":
        del release["vulnerabilities"]
    raw = json.dumps(release).encode()
    if case == "duplicate-key":
        raw = b'{"urls": [],' + raw[1:]
    elif case == "malformed":
        raw = b"{"
    elif case == "unavailable":
        raw = None
    with pytest.raises(ValueError, match="Ruff"):
        verify(files(OLD), files(NEW), raw, now=NOW)


def test_platform_tag_order_may_change_but_every_target_and_file_must_match(release):
    old = "-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl"
    new = "-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
    release["urls"] = [artifact(NEW, suffix) for suffix in (".tar.gz", new)]
    before = files(OLD, [".tar.gz", old])
    after = files(NEW, [".tar.gz", new])
    data = json.dumps(release).encode()
    assert verify(before, after, data, now=NOW)["artifact_count"] == 2
    for wrong in [new.replace("x86_64", "i686"), new.replace("manylinux2014_x86_64.", "")]:
        with pytest.raises(ValueError):
            verify(files(OLD, [".tar.gz", wrong]), after, data, now=NOW)
    with pytest.raises(ValueError):
        verify(before, files(NEW, [".tar.gz", old]), data, now=NOW)

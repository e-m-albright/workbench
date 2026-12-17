"""Offline evidence for a lock-only Ruff patch. No fetch, install or merge authority.

The caller supplies the complete pair of files from each revision and a separately
acquired PyPI release JSON response. It must independently check tree identity,
file modes, publisher provenance, current advisories and CI. Never take the
release record or the clock from a proposed change.
"""

import json
import re
import tomllib
from datetime import UTC, datetime

AGE_DAYS = 14
INDEX = "https://pypi.org/simple"
FILES = {"pyproject.toml", "uv.lock"}
ARTIFACT = re.compile(
    r"https://files\.pythonhosted\.org/packages/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{60}/"
    r"(ruff-[0-9.]+(?:\.tar\.gz|-[A-Za-z0-9_.-]{1,200}\.whl))"
)


def _require(condition):
    if not condition:
        raise ValueError("Incomplete evidence")


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _package(lock):
    parsed = tomllib.loads(lock)
    _require(type(parsed["version"]) is int and parsed["version"] == 1)
    (package,) = [p for p in parsed["package"] if p["name"].lower() == "ruff"]
    _require(package["name"] == "ruff" and package["source"] == {"registry": INDEX})
    _require(set(package) == {"name", "version", "source", "sdist", "wheels"})
    return package


def _filename(url, version, source):
    match = ARTIFACT.fullmatch(url)
    _require(match)
    name = match[1]
    if source:
        _require(name == f"ruff-{version}.tar.gz")
    else:
        _require(name.startswith(f"ruff-{version}-py3-none-") and name.endswith(".whl"))
    return name


def _artifacts(release, version, now):
    info = release["info"]
    _require(info["name"] == "ruff" and info["version"] == version and info["yanked"] is False)
    _require(info["requires_dist"] in (None, []) and release["vulnerabilities"] == [])
    _require(isinstance(release["urls"], list) and 2 <= len(release["urls"]) <= 100)
    rows, ages, hashes = {}, [], set()
    for obj in release["urls"]:
        kind = obj["packagetype"]
        _require(kind in ("sdist", "bdist_wheel") and obj["yanked"] is False)
        url, size, digest = obj["url"], obj["size"], obj["digests"]["sha256"]
        name = _filename(url, version, kind == "sdist")
        _require(name == obj["filename"] and name not in rows)
        _require(type(size) is int and 0 < size < 2**31)
        _require(re.fullmatch("[a-f0-9]{64}", digest) and digest not in hashes)
        hashes.add(digest)
        stamp = obj["upload_time_iso_8601"]
        _require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", stamp, re.ASCII))
        uploaded = datetime.fromisoformat(stamp)
        age = (now - uploaded).days
        _require(age >= AGE_DAYS)
        ages.append(age)
        # uv stores millisecond precision. Check age before truncating.
        text = uploaded.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3].rstrip("0").rstrip(".") + "Z"
        rows[name] = {"url": url, "hash": "sha256:" + digest, "size": size, "upload-time": text}
    return rows, min(ages)


def _platforms(records, version):
    # Wheel platform tags are alternatives. Ordering can change across releases.
    # Keep exact registry filenames for the lockfile reconstruction.
    prefix = f"ruff-{version}-py3-none-"
    targets = set()
    for name in records:
        if name.endswith(".whl"):
            tags = name.removeprefix(prefix).removesuffix(".whl").split(".")
            _require(all(re.fullmatch("[a-zA-Z0-9_]+", tag) for tag in tags))
            target = tuple(sorted(tags))
            _require(len(set(tags)) == len(tags) and target not in targets)
            targets.add(target)
    return targets


def _block(version, records):
    def entry(item):
        return (
            f'{{ url = "{item["url"]}", hash = "{item["hash"]}", '
            f'size = {item["size"]}, upload-time = "{item["upload-time"]}" }}'
        )

    source = records[f"ruff-{version}.tar.gz"]
    wheels = [entry(records[n]) for n in sorted(records) if n.endswith(".whl")]
    return "\n".join(
        [
            "[[package]]",
            'name = "ruff"',
            f'version = "{version}"',
            f'source = {{ registry = "{INDEX}" }}',
            "sdist = " + entry(source),
            "wheels = [",
            *[f"    {wheel}," for wheel in wheels],
            "]",
        ]
    )


def _check_manifest(manifest):
    dev = manifest["dependency-groups"]["dev"]
    project = manifest["project"]
    runtime = project["dependencies"]
    pattern = re.compile(r"\s*ruff\b", re.I)
    _require(isinstance(dev, list) and isinstance(runtime, list))
    (requirement,) = [dep for dep in dev if pattern.match(dep)]
    _require(re.fullmatch(r"ruff>=[0-9]+(?:\.[0-9]+){0,2}", requirement))
    for group in [runtime, *project.get("optional-dependencies", {}).values()]:
        _require(isinstance(group, list) and not any(pattern.match(dep) for dep in group))


def next_version(lock):
    original = _package(lock.decode())
    old = original["version"]
    _require(re.fullmatch(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}", old))
    prefix, patch = old.rsplit(".", 1)
    _require(int(patch) < 9999)
    return f"{prefix}.{int(patch) + 1}"


def _verify(before, after, release, now):
    _require(set(before) == set(after) == FILES)
    _require(
        all(
            isinstance(b, bytes) and len(b) <= 2_000_000
            for pair in (before, after)
            for b in pair.values()
        )
    )
    _require(before["pyproject.toml"] == after["pyproject.toml"])
    _check_manifest(tomllib.loads(before["pyproject.toml"].decode()))
    lock = before["uv.lock"].decode()
    original = _package(lock)
    old = original["version"]
    new = next_version(before["uv.lock"])
    source = original["sdist"]
    prior = {_filename(source["url"], old, True): source}
    for wheel in original["wheels"]:
        name = _filename(wheel["url"], old, False)
        _require(name not in prior)
        prior[name] = wheel
    records, age = _artifacts(release, new, now)
    _require(_platforms(prior, old) == _platforms(records, new))
    block = _block(old, prior)
    _require(lock.count(block) == 1)
    _require(after["uv.lock"] == lock.replace(block, _block(new, records)).encode())
    _require(_package(after["uv.lock"].decode())["version"] == new)
    return {
        "development_tool": "ruff",
        "from": old,
        "to": new,
        "artifact_count": len(records),
        "age_days_minimum": age,
        "publisher_verified": False,
    }


def verify(
    before: dict[str, bytes], after: dict[str, bytes], release: bytes, *, now: datetime
) -> dict:
    """Check supplied release metadata and exact bytes. This is never an approval."""
    try:
        _require(isinstance(now, datetime) and now.utcoffset() is not None)
        _require(isinstance(release, bytes) and len(release) <= 512_000)
        data = json.loads(release.decode(), object_pairs_hook=_unique)
        return _verify(before, after, data, now.astimezone(UTC))
    except (
        AttributeError,
        LookupError,
        RecursionError,
        TypeError,
        ValueError,
        OverflowError,
        OSError,
    ):
        raise ValueError("Ruff proof unavailable or rejected") from None

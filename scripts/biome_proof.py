"""Reconstruct a Biome patch from a trusted base and independently signed npm evidence.

The caller proves Git identity, the two blob paths and modes, and CI separately.
Nothing from the proposed tree is installed, imported or executed.

Use the official Linux or macOS Node distribution. Missing npm Sigstore,
unavailable trust roots, upstream identity changes and additional packages
all stop the proof. The release signature binds a package digest to its
publisher. It cannot prove that a legitimate upstream build is benign.
"""

import base64
import http.client
import json
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime

MAIN = "@biomejs/biome"
NAMES = (
    MAIN,
    *(
        f"@biomejs/cli-{platform}-{arch}"
        for platform in ("android", "darwin", "linux", "win32")
        for arch in ("arm64", "x64")
    ),
    "@biomejs/cli-linux-arm64-musl",
    "@biomejs/cli-linux-x64-musl",
)
PREDICATE = "https://slsa.dev/provenance/v1"
AGE_DAYS = 14
MANIFEST, LOCK = "package.json", "pnpm-lock.yaml"
SRI = r"sha512-[a-zA-Z0-9+/]{86}=="


def _require(condition):
    if not condition:
        raise ValueError("Incomplete proof")


def _unique(items):
    data = dict(items)
    _require(len(data) == len(items))
    return data


def _registry(path, payload=None):
    # Fixed origin, no redirects, no credentials and bounded JSON. The advisory
    # lookup includes only the eleven public package names and proposed version.
    connection = http.client.HTTPSConnection("registry.npmjs.org", timeout=10)
    try:
        connection.request(
            "GET" if payload is None else "POST",
            path,
            body=json.dumps(payload).encode() if payload else None,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        response = connection.getresponse()
        _require(response.status == 200)
        limit = 32_000_000 if path.startswith("/@") else 512_000
        body = response.read(limit + 1)
        _require(len(body) <= limit)
        return json.loads(body, object_pairs_hook=_unique)
    finally:
        connection.close()


# Use the verifier shipped with the official Node distribution's npm. Require
# the exact GitHub Actions certificate identity, immutable source identity and
# public transparency log inclusion. Keep the TUF cache isolated from other jobs.
_VERIFY = r"""
const path = require('node:path');
const {json} = require('node:stream/consumers');
const sigstore = require(path.resolve(path.dirname(process.execPath),
    '../lib/node_modules/npm/node_modules/sigstore'));
const issuer = 'https://token.actions.githubusercontent.com';
const signer = 'https://github.com/biomejs/biome/.github/workflows/release.yml@refs/heads/main';
let stage = 2;
async function verify() {
    const bundles = await json(process.stdin);
    const verifier = await sigstore.createVerifier({
        certificateIssuer: issuer, ctLogThreshold: 1, tlogThreshold: 1, retry: 0, timeout: 10000,
    });
    for (const bundle of bundles) {
        stage = 3;
        const {identity} = await verifier.verify(bundle);
        stage = 4;
        if (identity.subjectAlternativeName !== signer || identity.extensions.issuer !== issuer)
            throw new Error();
        // Fulcio source repository identifier, DER UTF8String.
        stage = 5;
        const repository = identity.oids.filter(
            x => x.oid.id.join('.') === '1.3.6.1.4.1.57264.1.15'
        );
        const expected = Buffer.from('\x0c\x09' + '671654508');
        if (repository.length !== 1 || !repository[0].value.equals(expected))
            throw new Error();
    }
    process.stdout.write('verified');
}
verify().catch(() => { process.exitCode = stage; });
"""


def _signatures(bundles):
    node = shutil.which("node")
    _require(node and len(bundles) == len(NAMES))
    with tempfile.TemporaryDirectory() as isolated:
        result = subprocess.run(
            [node, "--no-global-search-paths", "-e", _VERIFY],
            input=json.dumps(bundles).encode(),
            cwd=isolated,
            env={"HOME": isolated},
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=60,
        )
    _require(result.stdout == b"verified")


def _evidence(name, version, now):
    encoded = name.replace("/", "%2f")
    row = _registry("/" + encoded)
    meta = row["versions"][version]
    age = (now - datetime.fromisoformat(row["time"][version])).days
    _require(age >= AGE_DAYS and meta["name"] == name and meta["version"] == version)
    _require(not meta.get("deprecated") and not meta.get("hasInstallScript"))
    _require(isinstance(meta.get("scripts", {}), dict))
    _require(
        not any(
            hook in meta.get("scripts", {}) for hook in ("preinstall", "install", "postinstall")
        )
    )
    _require(
        not any(
            meta.get(key)
            for key in (
                "dependencies",
                "peerDependencies",
                "bundleDependencies",
                "bundledDependencies",
            )
        )
    )
    expected = dict.fromkeys(NAMES[1:], version) if name == MAIN else {}
    _require(meta.get("optionalDependencies", {}) == expected)
    integrity = meta["dist"]["integrity"]
    _require(re.fullmatch(SRI, integrity))
    digest = base64.b64decode(integrity[7:], validate=True)
    _require(base64.b64encode(digest).decode() == integrity[7:])
    attestations = _registry(f"/-/npm/v1/attestations/{encoded}@{version}")["attestations"]
    (bundle,) = [a["bundle"] for a in attestations if a["predicateType"] == PREDICATE]
    _require("messageSignature" not in bundle)
    envelope = bundle["dsseEnvelope"]
    _require(envelope["payloadType"] == "application/vnd.in-toto+json")
    statement = json.loads(
        base64.b64decode(envelope["payload"], validate=True), object_pairs_hook=_unique
    )
    _require(statement["predicateType"] == PREDICATE)
    subject = {"name": f"pkg:npm/%40{name[1:]}@{version}", "digest": {"sha512": digest.hex()}}
    _require(statement["subject"] == [subject])
    return integrity, age, bundle


def _once(text, old, new):
    _require(text.count(old) == 1)
    return text.replace(old, new)


def _rebuild(lock, old, new, hashes):
    spec = f"      '{MAIN}':\n        specifier: {old}\n        version: {old}\n"
    lock = _once(lock, spec, spec.replace(old, new))
    # pnpm 12 may prepend a separate toolchain document with its own snapshots.
    packages, snapshots = lock.rsplit("\nsnapshots:\n", 1)
    for name in NAMES:
        key = f"  '{name}@{old}':\n"
        updated = f"  '{name}@{new}':\n"
        resolution = "    resolution: {integrity: "
        before = packages.split(key + resolution)[1].split("}\n")[0]
        _require(re.fullmatch(SRI, before) and packages.count(key) == 1 and updated not in lock)
        packages = _once(packages, key + resolution + before, updated + resolution + hashes[name])
        snapshots = _once(snapshots, key, updated)
        if name != MAIN:
            snapshots = _once(snapshots, f"      '{name}': {old}\n", f"      '{name}': {new}\n")
    return (packages + "\nsnapshots:\n" + snapshots).encode()


def has_npm_advisories(version):
    """Use the same fixed package list for the proof and the final merge check."""
    _require(re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version))
    result = _registry("/-/npm/v1/security/advisories/bulk", {name: [version] for name in NAMES})
    _require(isinstance(result, dict))
    return bool(result)


def _verify(before, after):
    _require(set(before) == set(after) == {MANIFEST, LOCK})
    manifest = before[MANIFEST].decode()
    old = json.loads(manifest, object_pairs_hook=_unique)["devDependencies"][MAIN]
    _require(re.fullmatch(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}", old))
    prefix, patch = old.rsplit(".", 1)
    _require(int(patch) < 9999)
    new = f"{prefix}.{int(patch) + 1}"
    expected = _once(manifest, f'"{MAIN}": "{old}"', f'"{MAIN}": "{new}"')
    _require(after[MANIFEST] == expected.encode())
    now = datetime.now(UTC)
    hashes, ages, bundles = {}, [], []
    for name in NAMES:
        hashes[name], age, bundle = _evidence(name, new, now)
        ages.append(age)
        bundles.append(bundle)
    _require(len(set(hashes.values())) == len(NAMES))
    _require(after[LOCK] == _rebuild(before[LOCK].decode(), old, new, hashes))
    _signatures(bundles)
    _require(not has_npm_advisories(new))
    return {
        "development_tool": MAIN,
        "from": old,
        "to": new,
        "artifact_count": len(NAMES),
        "age_days_minimum": min(ages),
        "lock_contents_and_publisher_verified": True,
        "advisory_count": 0,
    }


def verify(before: dict[str, bytes], after: dict[str, bytes]) -> dict:
    """Return only allowlisted facts. Unavailable, malformed or stale evidence always holds."""
    try:
        return _verify(before, after)
    except (
        LookupError,
        TypeError,
        ValueError,
        AttributeError,
        RecursionError,
        OverflowError,
        OSError,
        http.client.HTTPException,
        subprocess.SubprocessError,
    ):
        raise ValueError("Biome proof unavailable or rejected") from None

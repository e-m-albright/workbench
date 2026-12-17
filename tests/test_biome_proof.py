"""Exercise the exact public dependency proof without installing candidate code."""

import base64
import copy
import hashlib
import importlib.util
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAIN = "@biomejs/biome"
PREDICATE = "https://slsa.dev/provenance/v1"


@pytest.fixture
def proof():
    spec = importlib.util.spec_from_file_location("proof", ROOT / "scripts/biome_proof.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def proposal(proof, monkeypatch):
    before = {name: (ROOT / name).read_bytes() for name in ("package.json", "pnpm-lock.yaml")}
    old = json.loads(before["package.json"])["devDependencies"][MAIN]
    prefix, patch = old.rsplit(".", 1)
    new = prefix + "." + str(int(patch) + 1)
    manifest = before["package.json"].replace(
        f'"{MAIN}": "{old}"'.encode(), f'"{MAIN}": "{new}"'.encode()
    )
    lock = before["pnpm-lock.yaml"].decode()
    rows = {"/-/npm/v1/security/advisories/bulk": {}}
    for name in proof.NAMES:
        digest = hashlib.sha512(name.encode()).digest()
        integrity = "sha512-" + base64.b64encode(digest).decode()
        old_hash = lock.split(f"'{name}@{old}':\n    resolution: {{integrity: ")[1].split("}")[0]
        lock = lock.replace(old_hash, integrity).replace(f"{name}@{old}", f"{name}@{new}")
        lock = lock.replace(f"'{name}': {old}\n", f"'{name}': {new}\n")
        stamp = (datetime.now(UTC) - timedelta(days=15)).isoformat()
        metadata = {
            "name": name,
            "version": new,
            "dist": {"integrity": integrity},
            "optionalDependencies": dict.fromkeys(proof.NAMES[1:], new) if name == MAIN else {},
        }
        encoded = name.replace("/", "%2f")
        rows["/" + encoded] = {"time": {new: stamp}, "versions": {new: metadata}}
        statement = {
            "predicateType": PREDICATE,
            "subject": [
                {"name": f"pkg:npm/%40{name[1:]}@{new}", "digest": {"sha512": digest.hex()}}
            ],
        }
        envelope = {
            "payloadType": "application/vnd.in-toto+json",
            "payload": base64.b64encode(json.dumps(statement).encode()).decode(),
        }
        rows[f"/-/npm/v1/attestations/{encoded}@{new}"] = {
            "attestations": [{"predicateType": PREDICATE, "bundle": {"dsseEnvelope": envelope}}]
        }
    spec = f"      '{MAIN}':\n        specifier: {old}\n        version: {old}\n"
    lock = lock.replace(spec, spec.replace(old, new))
    after = {"package.json": manifest, "pnpm-lock.yaml": lock.encode()}
    calls = []

    def registry(path, payload=None):
        if path.endswith("/bulk"):
            assert payload == {name: [new] for name in proof.NAMES}
        return copy.deepcopy(rows[path])

    monkeypatch.setattr(proof, "_registry", registry)
    monkeypatch.setattr(proof, "_signatures", lambda bundles: calls.extend(bundles))
    return before, after, rows, new, calls


def test_all_platforms_checked_and_sanitized(proof, proposal):
    before, after, _, version, calls = proposal
    facts = proof.verify(before, after)
    assert facts == {
        "development_tool": MAIN,
        "from": json.loads(before["package.json"])["devDependencies"][MAIN],
        "to": version,
        "artifact_count": 11,
        "age_days_minimum": 15,
        "lock_contents_and_publisher_verified": True,
        "advisory_count": 0,
    }
    assert len(calls) == 11


@pytest.mark.parametrize(
    "case",
    [
        "other-file",
        "manifest",
        "version-jump",
        "lock",
        "missing",
        "hash",
        "young",
        "missing-age",
        "hook",
        "additional-dep",
        "extra-platform",
        "invalid-sri",
        "advisory",
        "bad-reply",
        "wrong-subject",
        "wrong-digest",
        "missing-bundle",
        "ambiguous-envelope",
        "ambiguous",
        "signature-error",
    ],
)
def test_holds_incomplete_or_different_proof(case, proof, proposal, monkeypatch):
    before, after, rows, version, _ = proposal
    encoded = proof.NAMES[-1].replace("/", "%2f")
    row = rows["/" + encoded]
    meta = row["versions"][version]
    attestations = rows[f"/-/npm/v1/attestations/{encoded}@{version}"]["attestations"]
    if case == "other-file":
        after["x"] = b""
    if case == "manifest":
        after["package.json"] += b" "
    if case == "version-jump":
        after["package.json"] = after["package.json"].replace(version.encode(), b"9.9999.99999")
    if case == "lock":
        after["pnpm-lock.yaml"] += b"overrides: {}\n"
    if case == "missing":
        del before["pnpm-lock.yaml"]
    if case == "hash":
        after["pnpm-lock.yaml"] = after["pnpm-lock.yaml"].replace(b"sha512-", b"sha256-", 1)
    if case == "young":
        row["time"][version] = datetime.now(UTC).isoformat()
    if case == "missing-age":
        del row["time"]
    if case == "hook":
        meta["scripts"] = {"preinstall": "unexpected"}
    if case == "additional-dep":
        meta["dependencies"] = {"unexpected": "1"}
    if case == "extra-platform":
        meta["optionalDependencies"] = {"unexpected": "1"}
    if case == "invalid-sri":
        meta["dist"]["integrity"] = "sha512-AA=="
    if case in {"advisory", "bad-reply"}:
        rows["/-/npm/v1/security/advisories/bulk"] = {MAIN: [{}]} if case == "advisory" else []
    if case in {"wrong-subject", "wrong-digest"}:
        envelope = attestations[0]["bundle"]["dsseEnvelope"]
        statement = json.loads(base64.b64decode(envelope["payload"]))
        statement["subject"][0]["name" if case == "wrong-subject" else "digest"] = "other"
        envelope["payload"] = base64.b64encode(json.dumps(statement).encode()).decode()
    if case == "missing-bundle":
        attestations.clear()
    if case == "ambiguous-envelope":
        attestations[0]["bundle"]["messageSignature"] = {}
    if case == "ambiguous":
        attestations *= 2
    if case == "signature-error":

        def fail(_bundles):
            raise subprocess.CalledProcessError(1, "verification")

        monkeypatch.setattr(proof, "_signatures", fail)
    with pytest.raises(ValueError, match="proof"):
        proof.verify(before, after)


def test_signer_receives_no_runner_credentials_or_node_overrides(proof, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "fixture")
    monkeypatch.setenv("NODE_OPTIONS", "--unexpected")
    monkeypatch.setattr(proof.shutil, "which", lambda _: "/node")
    bundles = [{"dsseEnvelope": {}}] * 11

    def isolated(args, **kwargs):
        assert args[:3] == ["/node", "--no-global-search-paths", "-e"]
        assert kwargs["env"] == {"HOME": kwargs["cwd"]}
        assert list(Path(kwargs["cwd"]).iterdir()) == []
        assert json.loads(kwargs["input"]) == bundles
        assert kwargs["check"] and kwargs["timeout"] == 60
        return subprocess.CompletedProcess(args, 0, b"")

    monkeypatch.setattr(proof.subprocess, "run", isolated)
    with pytest.raises(ValueError):
        proof._signatures(bundles)


@pytest.mark.parametrize(
    "status,body", [(302, b"{}"), (200, b'{"x": 1, "x": 2}'), (200, b" " * 512001)]
)
def test_registry_refuses_redirects_duplicate_keys_and_oversize(proof, monkeypatch, status, body):
    class Registry:
        def __init__(self, host, timeout):
            assert host == "registry.npmjs.org" and timeout == 10
            self.status = status

        def request(self, method, path, **kwargs):
            assert method == "GET" and path == "/-/attestation"
            assert "Authorization" not in kwargs["headers"]

        def getresponse(self):
            return self

        def read(self, limit):
            return body[:limit]

        def close(self):
            pass

    monkeypatch.setattr(proof.http.client, "HTTPSConnection", Registry)
    with pytest.raises(ValueError):
        proof._registry("/-/attestation")

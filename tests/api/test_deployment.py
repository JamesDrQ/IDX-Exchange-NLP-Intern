"""Executed static packaging and asset checks; these are not container tests."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from deploy import prepare_assets, runtime_assets, healthcheck
from deploy.entrypoint import preflight
from deploy.verify_lock import verify

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def asset_fixture(tmp_path):
    manifest = {"files": {"data/models/model.bin": sha256(b"model").hexdigest(),
                         "data/models/week5_embeddings.npy": "unused"},
                "minilm_revision": "frozen", "minilm_files": {"config.json": sha256(b"config").hexdigest()},
                "punkt_sha256": sha256(b"punkt").hexdigest()}
    assets = tmp_path / "assets"
    values = {"data/models/model.bin": b"model",
        "huggingface/hub/" + runtime_assets.HUB_MODEL + "/snapshots/frozen/config.json": b"config",
        "nltk_data/tokenizers/punkt/PY3/english.pickle": b"punkt",
        "huggingface/hub/" + runtime_assets.HUB_MODEL + "/refs/main": b"frozen\n"}
    for name, value in values.items():
        path = assets / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    return assets, manifest


def test_exact_asset_allowlist_and_unchanged_bytes(asset_fixture):
    assets, manifest = asset_fixture
    assert runtime_assets.verify_assets(assets, manifest) == 4
    assert not any("embeddings" in p for p in runtime_assets.asset_hashes(manifest))


@pytest.mark.parametrize("change", ["missing", "modified", "extra", "symlink", "revision"])
def test_asset_verification_fails_closed(asset_fixture, change, tmp_path):
    assets, manifest = asset_fixture
    path = assets / "data/models/model.bin"
    if change == "missing":
        path.unlink()
    elif change == "modified":
        path.write_bytes(b"wrong")
    elif change == "extra":
        (assets / ".env").write_text("SYNTHETIC_PRIVATE_SENTINEL")
    elif change == "symlink":
        source = tmp_path / "outside.bin"
        source.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(source)
    else:
        (assets / "huggingface/hub" / runtime_assets.HUB_MODEL / "refs/main").write_text("other")
    with pytest.raises(ValueError):
        runtime_assets.verify_assets(assets, manifest)


def test_frozen_source_checksums_and_import_closure():
    sources = json.loads((ROOT / "deploy/runtime-sources.json").read_text())
    assert runtime_assets.verify_sources() == 18
    for name in sources:
        tree = ast.parse((ROOT / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("scripts."):
                assert node.module.replace(".", "/") + ".py" in sources


def test_source_tamper_is_rejected(tmp_path):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/runtime-sources.json").write_text(json.dumps({"source.py": sha256(b"safe").hexdigest()}))
    (tmp_path / "source.py").write_bytes(b"changed")
    with pytest.raises(ValueError, match="SOURCE_INTEGRITY"):
        runtime_assets.verify_sources(tmp_path)


def test_missing_mount_fails_before_startup_without_exception_details():
    result = subprocess.run([sys.executable, "-B", "-m", "deploy.entrypoint"], cwd=ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert json.loads(result.stderr) == {"event": "startup_failed", "code": "DEPLOYMENT_INTEGRITY_FAILED"}
    assert not result.stdout


def test_asset_preparation_refuses_existing_or_repo_destinations(tmp_path):
    for destination in (tmp_path, ROOT / "not-allowed-runtime-data"):
        with pytest.raises(ValueError):
            prepare_assets.prepare(destination, tmp_path, tmp_path / "missing")


def test_asset_preparation_rejects_bad_source_before_writing(tmp_path, monkeypatch):
    (tmp_path / "api").mkdir()
    (tmp_path / "api/artifact_manifest.json").write_text(json.dumps({"files": {"missing.bin": "wrong"},
        "minilm_files": {}, "minilm_revision": "frozen", "punkt_sha256": "wrong"}))
    monkeypatch.setattr(prepare_assets, "ROOT", tmp_path)
    destination = tmp_path.parent / (tmp_path.name + "-destination")
    with pytest.raises(OSError):
        prepare_assets.prepare(destination, tmp_path, tmp_path / "missing")
    assert not destination.exists()


def test_deployment_lock_linux_markers_and_hashes():
    assert verify()["linux_dependency_closure"] == "passed"


def test_context_is_exact_source_allowlist():
    allowed = set((ROOT / "deploy/build-context.txt").read_text().splitlines())
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    assert lines[1] == "**"
    reopened = {line[1:] for line in lines if line.startswith("!") and not line.endswith("/")}
    assert allowed == reopened
    assert all((ROOT / name).is_file() and not (ROOT / name).is_symlink() for name in allowed)
    assert not any(name.startswith(("data/", "docs/", "tests/", ".git/", ".venv/")) for name in allowed)
    assert not any(".env" in name or name.endswith((".sql", ".joblib", ".index", ".npy")) for name in allowed)
    for line in (ROOT / "Dockerfile").read_text().splitlines():
        if line.startswith("COPY "):
            assert set(line.split()[1:-1]) <= allowed


def test_container_security_and_startup_configuration():
    compose = yaml.safe_load((ROOT / "compose.api.yaml").read_text())
    api = compose["services"]["api"]
    assert api["user"] == "10001:10001" and api["read_only"]
    assert api["platform"] == "linux/arm64" and api["cap_drop"] == ["ALL"]
    assert api["volumes"][0]["read_only"] and not api["volumes"][0]["bind"]["create_host_path"]
    assert api["environment"]["API_ENABLE_DATABASE"] == "false"
    assert compose["networks"]["api"]["driver"] == "bridge"
    assert api["ports"] == ["127.0.0.1:8000:8000"]
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "@sha256:" in dockerfile and "USER 10001:10001" in dockerfile and "HEALTHCHECK" in dockerfile
    assert "--require-hashes" in dockerfile and "--no-deps" in dockerfile
    startup = (ROOT / "deploy/entrypoint.py").read_text()
    assert '"--workers", "1"' in startup and '"--no-access-log"' in startup
    assert '"--no-proxy-headers"' in startup and '"--reload"' not in startup


def test_healthcheck_failure_is_quiet(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise RuntimeError("SYNTHETIC_PRIVATE_SENTINEL")
    monkeypatch.setattr(healthcheck, "urlopen", fail)
    assert healthcheck.healthy() is False
    assert "SENTINEL" not in str(capsys.readouterr())


def test_punkt_verification_uses_the_frozen_py3_resource(monkeypatch):
    import nltk
    from api.config import Settings
    from api.services import Services

    original_find = nltk.data.find
    checked = []

    def minimal_bundle_find(name, *args, **kwargs):
        # A local NLTK installation can hide this missing unversioned path.
        if name == "tokenizers/punkt/english.pickle":
            raise LookupError("Unversioned resource is absent from the minimal bundle")
        checked.append(name)
        return original_find(name, *args, **kwargs)

    monkeypatch.setattr(nltk.data, "find", minimal_bundle_find)
    other_names = ("entities", "signals", "intent", "parser", "answerability",
                   "compliance", "semantic", "bm25", "structured")
    service = Services(Settings(), factories={name: object for name in other_names})
    try:
        service.initialize()
        assert "summarizer" in service.components
        assert "tokenizers/punkt/PY3/english.pickle" in checked
        assert service.require("summarizer").lead2_summary("A sunny patio. A covered porch.")
    finally:
        service.close()

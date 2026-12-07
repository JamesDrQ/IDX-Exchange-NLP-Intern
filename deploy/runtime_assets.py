"""Exact, content-verified runtime asset allowlist. No model deserialization here."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB_MODEL = "models--sentence-transformers--all-MiniLM-L6-v2"


def digest(path):
    with Path(path).open("rb") as handle:
        return sha256(handle.read()).hexdigest()


def asset_hashes(manifest):
    # Embeddings are only used to build the existing index. Never package/rebuild.
    hashes = {name: value for name, value in manifest["files"].items()
              if name != "data/models/week5_embeddings.npy"}
    prefix = f"huggingface/hub/{HUB_MODEL}/snapshots/{manifest['minilm_revision']}"
    hashes.update({f"{prefix}/{name}": value for name, value in manifest["minilm_files"].items()})
    hashes["nltk_data/tokenizers/punkt/PY3/english.pickle"] = manifest["punkt_sha256"]
    return hashes


def verify_assets(assets, manifest):
    assets = Path(assets)
    hashes = asset_hashes(manifest)
    reference = f"huggingface/hub/{HUB_MODEL}/refs/main"
    expected = set(hashes) | {reference}
    actual = {str(p.relative_to(assets)) for p in assets.rglob("*") if p.is_file()}
    if actual != expected or any(p.is_symlink() for p in assets.rglob("*")):
        raise ValueError("RUNTIME_ASSET_ALLOWLIST_FAILED")
    for name, expected_hash in hashes.items():
        if digest(assets / name) != expected_hash:
            raise ValueError("RUNTIME_ASSET_INTEGRITY_FAILED")
    if (assets / reference).read_text().strip() != manifest["minilm_revision"]:
        raise ValueError("RUNTIME_MODEL_REVISION_FAILED")
    return len(expected)


def verify_sources(root=ROOT):
    root = Path(root)
    sources = json.loads((root / "deploy/runtime-sources.json").read_text())
    for name, expected in sources.items():
        if digest(root / name) != expected:
            raise ValueError("RUNTIME_SOURCE_INTEGRITY_FAILED")
    return len(sources)

"""Copy only existing verified assets into a new private runtime mount directory.

No downloads, artifact conversion, model loading, training, or index generation.
The destination must be outside the repository and must not exist.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

from deploy.runtime_assets import ROOT, HUB_MODEL, asset_hashes, digest, verify_assets


def prepare(destination, hub_cache, punkt):
    destination = Path(destination).resolve()
    if destination == ROOT or ROOT in destination.parents or destination.exists():
        raise ValueError("ASSET_DESTINATION_MUST_BE_NEW_AND_OUTSIDE_REPOSITORY")
    manifest = json.loads((ROOT / "api/artifact_manifest.json").read_text())
    mappings = {}
    for name, expected in asset_hashes(manifest).items():
        if name.startswith("data/"):
            source = ROOT / name
        elif name.startswith("huggingface/hub/"):
            source = Path(hub_cache) / name.removeprefix("huggingface/hub/")
        else:
            source = Path(punkt)
        if digest(source) != expected:
            raise ValueError("SOURCE_ASSET_INTEGRITY_FAILED")
        mappings[name] = source
    destination.mkdir(mode=0o700, parents=True)
    for name, source in mappings.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)  # Dereference verified cache symlinks.
        target.chmod(0o444)
    reference = destination / "huggingface/hub" / HUB_MODEL / "refs/main"
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_text(manifest["minilm_revision"] + "\n")
    reference.chmod(0o444)
    # Private parent access on host; mounted root must be traversable by UID 10001.
    for path in destination.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
    destination.chmod(0o755)
    return verify_assets(destination, manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--hub-cache", type=Path, required=True)
    parser.add_argument("--punkt", type=Path, required=True)
    args = parser.parse_args()
    try:
        count = prepare(args.destination, args.hub_cache, args.punkt)
    except Exception:
        print("Asset preparation failed; check destination and approved source checksums.", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"verified_runtime_files": count, "credentials_copied": False}))

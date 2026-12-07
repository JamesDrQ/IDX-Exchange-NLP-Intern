"""Verify wheel tags, exact pins, hashes, and Linux-specific dependency closure.

This static check cannot prove that Linux native libraries load successfully.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]


def verify(wheelhouse=None):
    manifest = json.loads((ROOT / "deploy/linux-dependencies.json").read_text())
    packages = {canonicalize_name(p["name"]): p for p in manifest["packages"]}
    lines = [line for line in (ROOT / "requirements-api-linux-arm64.lock").read_text().splitlines()
             if line and not line.startswith("#")]
    locked = {}
    for line in lines:
        requirement, hash_value = line.split(" --hash=sha256:")
        req = Requirement(requirement)
        key = canonicalize_name(req.name)
        assert key not in locked, "Duplicate lock entry"
        locked[key] = (req, hash_value)
    assert set(locked) == set(packages), "Lock/metadata package mismatch"
    env = default_environment()
    env.update(sys_platform="linux", platform_system="Linux", platform_machine="aarch64",
               python_version="3.11", python_full_version="3.11.16", extra="")
    extras = defaultdict(set)
    # Extras requested by active dependencies must also have their closure checked.
    for _ in range(len(packages)):
        changed = False
        for name, p in packages.items():
            for raw in p["requires_dist"]:
                req = Requirement(raw)
                active = req.marker is None or any(req.marker.evaluate({**env, "extra": extra})
                    for extra in {"", *extras[name]})
                if not active:
                    continue
                key = canonicalize_name(req.name)
                assert key in packages, f"Missing Linux dependency: {key}"
                assert packages[key]["version"] in req.specifier, f"Incompatible dependency: {key}"
                previous = len(extras[key])
                extras[key].update(req.extras)
                changed |= len(extras[key]) != previous
        if not changed:
            break
    for key, p in packages.items():
        req, digest = locked[key]
        assert digest == p["sha256"] and len(digest) == 64
        assert req.url or str(req.specifier) == "==" + p["version"]
        name, version, _, tags = parse_wheel_filename(p["wheel"])
        assert name == key and str(version) == p["version"]
        assert any(t.platform == "any" or (t.platform.startswith("manylinux")
                   and t.platform.endswith("_aarch64")) for t in tags), "Wrong wheel architecture"
        if wheelhouse is not None:
            path = Path(wheelhouse) / p["wheel"]
            assert sha256(path.read_bytes()).hexdigest() == digest, "Wheel hash mismatch"
    return {"packages": len(packages), "target": manifest["target"],
            "linux_dependency_closure": "passed", "wheel_hashes_verified": wheelhouse is not None,
            "linux_execution_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.wheelhouse), indent=2))

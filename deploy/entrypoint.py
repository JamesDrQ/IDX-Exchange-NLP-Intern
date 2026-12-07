"""Fail closed before importing/loading models; exec a single Uvicorn worker."""
import json
import os
from pathlib import Path
import sys

from deploy.runtime_assets import ROOT, verify_assets, verify_sources


def preflight(assets=Path("/assets"), root=ROOT):
    manifest = json.loads((root / "api/artifact_manifest.json").read_text())
    return {"assets_verified": verify_assets(assets, manifest),
            "sources_verified": verify_sources(root)}


if __name__ == "__main__":
    try:
        result = preflight()
    except Exception:
        print('{"event":"startup_failed","code":"DEPLOYMENT_INTEGRITY_FAILED"}', file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"event": "deployment_integrity_verified", **result}), flush=True)
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "api.main:create_app",
        "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1",
        "--no-access-log", "--no-proxy-headers"])

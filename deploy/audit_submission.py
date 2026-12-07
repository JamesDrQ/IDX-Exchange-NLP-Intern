"""Read-only Week 10 allowlist audit. Never print or persist secret values.

Bounded heuristic scan plus exact matches to the previously documented exposed
credential. This does not attest credential rotation or redistribution rights.
"""
import ast
import csv
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_PATHS = ("scripts/data_loading.py", "tests/test_setup.py", "scripts/benchmark_week5.py")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL)


def history_evidence():
    revisions = {}
    values = set()
    for path in HISTORICAL_PATHS:
        for commit in git("log", "--all", "--format=%H", "--", path).decode().splitlines():
            try:
                blob = git("show", commit + ":" + path)
                tree = ast.parse(blob.decode())
            except (subprocess.CalledProcessError, SyntaxError, UnicodeDecodeError):
                continue
            revisions[(path, git("rev-parse", commit + ":" + path).decode().strip())] = blob
            for node in ast.walk(tree):
                candidates = []
                if isinstance(node, ast.keyword) and node.arg == "password":
                    candidates.append(node.value)
                if isinstance(node, ast.Dict):
                    candidates += [v for k, v in zip(node.keys, node.values)
                                   if isinstance(k, ast.Constant) and k.value == "password"]
                for value in candidates:
                    if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value:
                        if value.value not in {"password", "test", "test_password", "example"}:
                            values.add(value.value.encode())
    exposed = {(path, oid) for (path, oid), content in revisions.items()
               if any(value in content for value in values)}
    return values, exposed


def audit():
    names = (ROOT / "docs/week10_submission_files.txt").read_text().splitlines()
    assert names == sorted(set(names)), "Submission allowlist must be unique and sorted"
    contents = {}
    problems = []
    for name in names:
        path = ROOT / name
        if Path(name).is_absolute() or ".." in Path(name).parts or path.is_symlink() or not path.is_file():
            problems.append({"file": name, "code": "INVALID_ALLOWLIST_PATH"})
            continue
        contents[name] = path.read_bytes()
        if any(part in {"data", "models", ".git", ".venv", "__pycache__"} for part in path.relative_to(ROOT).parts):
            problems.append({"file": name, "code": "PROHIBITED_SUBMISSION_PATH"})
        if any(line.rstrip() != line for line in contents[name].decode().splitlines()):
            problems.append({"file": name, "code": "TRAILING_WHITESPACE"})
    values, exposed = history_evidence()
    tracked = [name for name in git("ls-files", "-z").decode().split("\0") if name]
    current_matches = [name for name in tracked if (ROOT / name).is_file()
                       and any(value in (ROOT / name).read_bytes() for value in values)]
    # Known credential values are checked in-memory and never returned.
    patterns = [rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
                rb"\bAKIA[A-Z0-9]{16}\b", rb"\bgh[pousr]_[A-Za-z0-9]{30,}\b"]
    for name, raw in contents.items():
        if any(value in raw for value in values) or any(re.search(pattern, raw) for pattern in patterns):
            problems.append({"file": name, "code": "POTENTIAL_SECRET"})
    # Exact private remarks and sufficiently long excerpts, without logging text/IDs.
    corpus = ROOT / "data/processed/week5_listings.csv"
    private_matches = set()
    with corpus.open(newline="") as handle:
        for row in csv.DictReader(handle):
            remarks = row.get("remarks", "").strip().encode()
            if len(remarks) < 80:
                continue
            for name, raw in contents.items():
                if remarks in raw or any(remarks[i:i+80] in raw for i in range(0, len(remarks)-79, 40)):
                    private_matches.add(name)
    problems += [{"file": name, "code": "PRIVATE_CORPUS_EXCERPT"} for name in sorted(private_matches)]
    return {"allowlisted_files": len(names), "problems": problems,
            "historical_exposure_reachable_blobs": len({oid for _, oid in exposed}),
            "historical_exposure_paths": sorted({path for path, _ in exposed}),
            "historical_exposure_unresolved": bool(exposed), "rotation_evidence_available": False,
            "current_tracked_exact_secret_matches": current_matches,
            "scope": "Local reachable Git refs and allowlisted files; heuristic scan, not a comprehensive security attestation."}


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["problems"] else 0)

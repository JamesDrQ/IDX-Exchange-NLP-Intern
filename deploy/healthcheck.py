"""Readiness probe without third-party tools or sensitive failure output."""
import json
import sys
from urllib.request import urlopen


def healthy():
    try:
        with urlopen("http://127.0.0.1:8000/ready", timeout=4) as response:
            return response.status == 200 and json.load(response)["status"] == "ready"
    except Exception:
        return False


if __name__ == "__main__":
    sys.exit(0 if healthy() else 1)

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Dict, Tuple

OWNER = "Miinitss"
REPOS: Tuple[Tuple[str, str], ...] = (
    ("genesis", "Caveine-Genesis-Code"),
    ("support", "Caveine-Support-Code"),
    ("zephyr", "Caveine-Zephyr-Code"),
    ("ai", "CaveineAI-Primary-Code"),
    ("arbiter", "Caveine-Arbiter-Code"),
)

STATE_STYLE: Dict[str, Tuple[str, str]] = {
    "success": ("Active", "B4E4D8"),
    "pending": ("Pending", "F5DDA6"),
    "failure": ("Failed", "F2A6B8"),
    "error": ("Failed", "F2A6B8"),
    "unknown": ("Unknown", "C9C3F5"),
}


def build_badge_payload(state: str) -> Dict[str, object]:
    norm = (state or "unknown").strip().lower()
    msg, color = STATE_STYLE.get(norm, STATE_STYLE["unknown"])
    return {
        "schemaVersion": 1,
        "label": "Discloud",
        "message": msg,
        "color": color,
        "labelColor": "1F2A44",
    }


def fetch_discloud_state(repo: str, token: str) -> str:
    url = f"https://api.github.com/repos/{OWNER}/{repo}/commits/main/status"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "Caveine-Discloud-Status-Badge",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"[WARN] {repo}: HTTP {exc.code} reading commit status")
        return "unknown"
    except Exception as exc:
        print(f"[WARN] {repo}: {exc}")
        return "unknown"

    for st in data.get("statuses") or []:
        ctx = str(st.get("context") or "").lower()
        if "discloud" in ctx:
            return str(st.get("state") or "unknown").lower()

    overall = str(data.get("state") or "").lower()
    if overall in ("success", "pending", "failure", "error"):
        return overall
    return "unknown"


def main() -> None:
    os.makedirs("dist", exist_ok=True)
    demo = "--demo" in sys.argv
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not demo and not token:
        raise SystemExit("Missing GH_TOKEN or GITHUB_TOKEN")

    for key, repo in REPOS:
        state = "success" if demo else fetch_discloud_state(repo, token)
        payload = build_badge_payload(state)
        out_path = os.path.join("dist", f"discloud-{key}.json")
        with open(out_path, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False)
        print(f"{key:8s} ({repo}): {state} -> {out_path}")


if __name__ == "__main__":
    main()

"""Refresh the profile's analytics badges.

GitHub keeps only 14 days of traffic (clones, views), so each run merges the latest 14 days into
data/traffic.json and the badges show the running totals. Downloads come from the GitHub releases API
and the Hugging Face Hub API, which keep their own all-time counts.

Env: TRAFFIC_TOKEN, a fine-grained token with read-only "Administration" access to the tracked repos
(traffic needs it). Without it, traffic is skipped and only the download badges are refreshed.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OWNER = "Anime-Shhh"
REPOS = ["osu-gen", "AnyManga-Backend", "AnyManga-frontend"]
HF_MODEL = "anime-shh/osu-beatmap-generator-v3"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "traffic.json"
BADGES = ROOT / "data" / "badges"
COLOR = "7c3aed"


def get(url, token=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.load(r)


def short(n):
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    if n >= 10_000:
        return f"{n / 1e3:.0f}k"
    if n >= 1_000:
        return f"{n / 1e3:.1f}k"
    return str(n)


def badge(name, label, value):
    BADGES.mkdir(parents=True, exist_ok=True)
    body = {"schemaVersion": 1, "label": label, "message": short(value), "color": COLOR, "labelColor": "black"}
    (BADGES / f"{name}.json").write_text(json.dumps(body) + "\n")


def main():
    data = json.loads(DATA.read_text()) if DATA.exists() else {"repos": {}}
    token = os.environ.get("TRAFFIC_TOKEN")
    gh_token = token or os.environ.get("GITHUB_TOKEN")

    for repo in REPOS:
        entry = data["repos"].setdefault(repo, {"clones": {}, "views": {}})
        if token:
            for kind in ("clones", "views"):
                days = get(f"https://api.github.com/repos/{OWNER}/{repo}/traffic/{kind}", token)[kind]
                for d in days:          # later runs overwrite a day's partial count with the final one
                    entry[kind][d["timestamp"][:10]] = [d["count"], d["uniques"]]
        releases = get(f"https://api.github.com/repos/{OWNER}/{repo}/releases?per_page=100", gh_token)
        entry["release_downloads"] = sum(a["download_count"] for r in releases for a in r.get("assets", []))
        entry["clones_total"] = sum(c for c, _ in entry["clones"].values())
        entry["views_total"] = sum(c for c, _ in entry["views"].values())
        entry["tracked_since"] = min(entry["clones"], default=None)
        badge(f"{repo}-clones", "clones", entry["clones_total"])
        badge(f"{repo}-views", "views", entry["views_total"])

    hf = get(f"https://huggingface.co/api/models/{HF_MODEL}?expand%5B%5D=downloadsAllTime&expand%5B%5D=downloads")
    data["huggingface"] = {"model": HF_MODEL, "downloads_all_time": hf.get("downloadsAllTime", 0),
                           "downloads_30d": hf.get("downloads", 0)}
    badge("hf-downloads", "model downloads", data["huggingface"]["downloads_all_time"])

    data["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    print(json.dumps({r: {k: data["repos"][r][k] for k in ("clones_total", "views_total", "release_downloads")}
                      for r in REPOS} | {"hf": data["huggingface"]}))


if __name__ == "__main__":
    main()

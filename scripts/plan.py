"""Pick the two latest ESPHome monthly releases and the current commit of every component."""
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def latest_two(releases):
    """The newest patch of each of the two newest stable months, oldest first."""
    months = {}
    for name, files in releases.items():
        m = re.fullmatch(r"(\d{4})\.(\d{1,2})\.(\d+)", name)
        if not m or not files or all(f.get("yanked") for f in files):
            continue
        year, month, patch = map(int, m.groups())
        months[year, month] = max(months.get((year, month), (-1, "")), (patch, name))
    return [months[k][1] for k in sorted(months)[-2:]]


def head(repo, fallback):
    proc = subprocess.run(["git", "ls-remote", f"https://github.com/{repo}", "HEAD"],
                          capture_output=True, text=True, timeout=60, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    sha = proc.stdout.split()[0] if proc.returncode == 0 and proc.stdout else ""
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else fallback


def main():
    components = json.loads((ROOT / "data/components.json").read_text())
    with urllib.request.urlopen("https://pypi.org/pypi/esphome/json", timeout=60) as response:
        versions = latest_two(json.load(response)["releases"])
    out = {"ids": [c["id"] for c in components], "versions": versions,
           "shas": {c["id"]: head(c["repo"], c["sha"]) for c in components}}
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        for key, value in out.items():
            f.write(f"{key}={json.dumps(value)}\n")


if __name__ == "__main__":
    main()

"""Turn the probe results of one run into data/results.json.

The result files come from jobs that ran third-party code, so every field is validated.
"""
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/jesusborobia3/esphome-components-status"
VERSION = re.compile(r"\d{4}\.\d{1,2}\.\d+")


class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl)  # the signed storage URL must not get the token


def fetch(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    return urllib.request.build_opener(NoAuthRedirect).open(req, timeout=60).read()


def own_code(result, names):
    """True when the compiler error points into one of the component's own source files."""
    if result["stage"] != "compile":
        return False
    return any(re.search(rf"src/esphome/components/{re.escape(n)}/[\w./-]+:\d+(:\d+)?: (fatal )?error:",
                         result["error"]) for n in names)


def classify(old, new, names):
    """Only blame a component when the evidence is in its own code, or the same input built before."""
    if old is None or new is None:
        return "missing"
    if old["ok"] and new["ok"]:
        return "builds"
    if new["ok"]:
        return "needs-new"
    if old["ok"]:
        real = new["stage"] in ("config", "compile") and new["error"] != "timeout"
        return "broke" if real else "unclear"
    return "broken" if own_code(new, names) else "unclear"


def clean(raw):
    tries = raw.get("tries") if isinstance(raw.get("tries"), list) else []
    return [{"example": str(t.get("example", ""))[:200], "ok": t.get("ok") is True,
             "stage": str(t.get("stage", ""))[:10], "error": str(t.get("error", ""))[:1500]}
            for t in tries[:3] if isinstance(t, dict)]


def pair(old, new, examples):
    """The two results to compare, always built from the same example.

    Prefer the first example the previous release built, then the first one the current release built
    (it needs the current one), then the first one that reached the furthest.
    """
    before = {t["example"]: t for t in old or []}
    after = {t["example"]: t for t in new or []}
    common = [e for e in examples if e in before and e in after]
    for wanted in (lambda e: before[e]["ok"], lambda e: after[e]["ok"],
                   lambda e: "compile" in (before[e]["stage"], after[e]["stage"]), lambda e: True):
        for example in common:
            if wanted(example):
                return example, before[example], after[example]
    return None, None, None


def rows(components, results, old, new, shas):
    out = []
    for c in components:
        examples = c.get("examples") or [c["example"]]
        example, first, second = pair(results.get((c["id"], old)), results.get((c["id"], new)), examples)
        row = {k: v for k, v in c.items() if k != "examples"}
        out.append({**row, "example": example or c["example"], "sha": shas.get(c["id"], c["sha"]),
                    "status": classify(first, second, c["components"]), "results": {old: first, new: second}})
    return out


def events(before, after, versions, today):
    """One event each time a component's status changes. The first run adds nothing."""
    was = {r["id"]: r["status"] for r in before}
    return [{"id": r["id"], "repo": r["repo"], "from": was[r["id"]], "to": r["status"],
             "versions": versions, "date": today}
            for r in after if r["id"] in was and was[r["id"]] != r["status"]
            and "missing" not in (was[r["id"]], r["status"])]


def read(name, default):
    path = ROOT / "data" / name
    return json.loads(path.read_text()) if path.exists() else default


def main(run_id, old, new, shas):
    if not (VERSION.fullmatch(old) and VERSION.fullmatch(new)):
        raise SystemExit("bad version")
    components = read("components.json", [])
    known = {c["id"] for c in components}
    results, page = {}, 1
    while True:
        artifacts = json.loads(fetch(f"{API}/actions/runs/{run_id}/artifacts?per_page=100&page={page}"))["artifacts"]
        for artifact in artifacts:
            m = re.fullmatch(r"result-(.+)-(" + VERSION.pattern + ")", artifact["name"])
            if not m or m[1] not in known or m[2] not in (old, new):
                continue
            with zipfile.ZipFile(io.BytesIO(fetch(artifact["archive_download_url"]))) as archive:
                with archive.open("result.json") as f:
                    results[m[1], m[2]] = clean(json.loads(f.read(20000)))
        if len(artifacts) < 100:
            break
        page += 1
    if len(results) < 0.9 * 2 * len(components):
        raise SystemExit(f"only {len(results)} results, not publishing")
    out = rows(components, results, old, new, shas)
    before = read("results.json", {"rows": []})
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log = read("events.json", []) + events(before["rows"], out, [old, new], today)
    data = {"date": today, "versions": [old, new], "run": run_id, "rows": out}
    (ROOT / "data/results.json").write_text(json.dumps(data, indent=1) + "\n")
    (ROOT / "data/events.json").write_text(json.dumps(log[-200:], indent=1) + "\n")
    for row in out:
        print(f"{row['status']:9} {row['repo']}")


if __name__ == "__main__":
    shas = json.loads(os.environ.get("SHAS") or "{}")
    main(int(sys.argv[1]), sys.argv[2], sys.argv[3],
         {k: v for k, v in shas.items() if re.fullmatch(r"[0-9a-f]{40}", str(v))})

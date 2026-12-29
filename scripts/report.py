"""Turn the probe results of one run into data/results.json.

The result files come from jobs that ran third-party code, so every field is validated.
"""
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/jesusborobia3/esphome-components-status"
OLD, NEW = "2026.11.3", "2026.12.3"


class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return urllib.request.Request(newurl)  # the signed storage URL must not get the token


def fetch(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    return urllib.request.build_opener(NoAuthRedirect).open(req, timeout=60).read()


def classify(old, new):
    if old is None or new is None:
        return "missing"
    if old["ok"] and new["ok"]:
        return "builds"
    if old["ok"]:
        return "broke"
    if new["ok"]:
        return "fixed"
    return "unclear"


def clean(raw):
    return {"ok": raw.get("ok") is True, "stage": str(raw.get("stage", ""))[:10], "error": str(raw.get("error", ""))[:1500]}


def rows(components, results):
    return [{**c, "status": classify(results.get((c["id"], OLD)), results.get((c["id"], NEW))),
             "results": {v: results.get((c["id"], v)) for v in (OLD, NEW)}} for c in components]


def main(run_id):
    components = json.loads((ROOT / "data/components.json").read_text())
    results, page = {}, 1
    while True:
        artifacts = json.loads(fetch(f"{API}/actions/runs/{run_id}/artifacts?per_page=100&page={page}"))["artifacts"]
        for artifact in artifacts:
            version = artifact["name"].rsplit("-", 1)[-1]
            component = artifact["name"][len("result-"):-len(version) - 1]
            with zipfile.ZipFile(io.BytesIO(fetch(artifact["archive_download_url"]))) as archive:
                results[component, version] = clean(json.loads(archive.read("result.json")[:20000]))
        if len(artifacts) < 100:
            break
        page += 1
    out = rows(components, results)
    (ROOT / "data/results.json").write_text(json.dumps(out, indent=1) + "\n")
    for row in out:
        new = row["results"][NEW] or {}
        print(f"{row['status']:8} {row['repo']:55} {new.get('stage')}")


if __name__ == "__main__":
    main(int(sys.argv[1]))

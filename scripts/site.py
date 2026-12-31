"""Static page and RSS feed from data/results.json and data/events.json."""
import json
from email.utils import format_datetime
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/jesusborobia3/esphome-components-status"
BASE = "https://jesusborobia3.github.io/esphome-components-status/"
LABELS = {
    "broke": "Broke with {new}",
    "broken": "Fails on both (error in the component's code)",
    "needs-new": "Only builds with {new}",
    "unclear": "Not conclusive (example or test harness)",
    "missing": "No result",
    "builds": "Builds",
}
CSS = """body{font:16px/1.5 system-ui,sans-serif;margin:0 auto;max-width:60rem;padding:1rem}
li{border-top:1px solid #ccc;padding:.6rem 0;overflow-wrap:anywhere}ul{list-style:none;padding:0}
pre{overflow-x:auto;font-size:.8rem}.broke,.broken{color:#b00020}@media(prefers-color-scheme:dark){
body{background:#111;color:#ddd}a{color:#8ab4f8}.broke,.broken{color:#ff8a80}}"""


def label(status, old, new):
    return LABELS[status].format(old=old, new=new)


def item(row, old, new):
    repo, sha = escape(row["repo"]), quote(row["sha"])
    result = row["results"].get(new) or {}
    error = ""
    if row["status"] in ("broke", "broken", "unclear") and result.get("error"):
        error = f"<details><summary>First error with {escape(new)}</summary><pre>{escape(result['error'])}</pre></details>"
    return (f'<li id="{escape(row["id"])}"><a href="https://github.com/{repo}">{repo}</a> '
            f'<span class="{row["status"]}">{escape(label(row["status"], old, new))}</span><br>'
            f'<small>{escape(", ".join(row["components"]))} · example '
            f'<a href="https://github.com/{repo}/blob/{sha}/{quote(row["example"])}">{escape(row["example"])}</a>'
            f'</small>{error}</li>')


def page(data):
    old, new = data["versions"]
    order = list(LABELS)
    rows = sorted(data["rows"], key=lambda r: (order.index(r["status"]), -r.get("stars", 0)))
    summary = " · ".join(f'{sum(r["status"] == s for r in rows)} {label(s, old, new).lower()}'
                         for s in order if any(r["status"] == s for r in rows))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ESPHome external components: {escape(old)} vs {escape(new)}</title>
<link rel="alternate" type="application/rss+xml" href="feed.xml"><style>{CSS}</style></head><body>
<h1>Do these ESPHome external components still build?</h1>
<p>{len(rows)} components compiled from their own example YAML with ESPHome {escape(old)} and {escape(new)},
with dummy secrets. Checked {escape(data["date"])}. <a href="feed.xml">RSS of changes</a> ·
<a href="{REPO}">source and data</a> · <a href="{REPO}/issues">report a wrong row</a></p>
<p>{escape(summary)}</p>
<p>A green build does not mean the component works on your board: only the example was compiled.</p>
<ul>{"".join(item(r, old, new) for r in rows)}</ul><script data-goatcounter="https://jesusbs14.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body></html>
"""


def feed(events):
    items = ""
    for e in reversed(events[-50:]):
        old, new = e["versions"]
        when = datetime.strptime(e["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        link = BASE + "#" + quote(e["id"])
        items += (f'<item><title>{escape(e["repo"])}: {escape(label(e["to"], old, new))}</title>'
                  f'<link>{escape(link)}</link><guid isPermaLink="false">{escape(e["id"])}-{e["date"]}-{e["to"]}</guid>'
                  f'<pubDate>{format_datetime(when)}</pubDate></item>')
    return ('<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>'
            f'<title>ESPHome external components status</title><link>{BASE}</link>'
            f'<description>Components whose build result changed</description>{items}</channel></rss>\n')


def main():
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page(json.loads((ROOT / "data/results.json").read_text())), encoding="utf-8")
    (out / "feed.xml").write_text(feed(json.loads((ROOT / "data/events.json").read_text())), encoding="utf-8")


if __name__ == "__main__":
    main()

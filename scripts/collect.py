"""Pick external component repos with a usable example YAML. Reads the GitHub API only."""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

TOPICS = ["esphome-component", "esphome-external-component", "esphome-components"]
EXAMPLES = 3  # complete configs kept per repo, tried in order
PER_OWNER = 2  # so one prolific author does not decide the figures
SKIP = re.compile(r"(^|/)(\.github|\.vscode|secrets|tests?/fixtures)(/|\.|$)")


def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def raw(repo, sha, path):
    url = f"https://raw.githubusercontent.com/{repo}/{sha}/{urllib.request.quote(path)}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def is_device_config(text):
    """A complete device config: has a platform and uses external components."""
    top = set(re.findall(r"^([a-z0-9_]+):", text, re.M))
    platform = top & {"esp32", "esp8266", "rp2040", "bk72xx", "rtl87xx"}
    return "esphome" in top and bool(platform) and "external_components" in top


def rank_example(path):
    """Shallow, example-named files first."""
    name = path.rsplit("/", 1)[-1].lower()
    return (path.count("/"), 0 if "example" in name else 1, "test" in path.lower(), len(path), path)


def candidates(repo, sha, paths):
    """Up to EXAMPLES complete device configs, best first."""
    yamls = sorted((p for p in paths if p.endswith((".yaml", ".yml")) and not SKIP.search(p)), key=rank_example)
    found = []
    for path in yamls[:25]:
        if is_device_config(raw(repo, sha, path)):
            found.append(path)
            if len(found) == EXAMPLES:
                break
    return found


def tree(repo, sha):
    entries = api(f"https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1")["tree"]
    return [t["path"] for t in entries if t["type"] == "blob"]


def backfill():
    """Add the extra examples to the existing sample without changing which repos are in it."""
    path = Path(__file__).resolve().parents[1] / "data/components.json"
    components = json.loads(path.read_text())
    for c in components:
        found = candidates(c["repo"], c["sha"], tree(c["repo"], c["sha"]))
        c["examples"] = [c["example"]] + [p for p in found if p != c["example"]][:EXAMPLES - 1]
        print(c["repo"], len(c["examples"]), file=sys.stderr)
    path.write_text(json.dumps(components, indent=1) + "\n")


def component_names(paths):
    return sorted({p.split("/")[1] for p in paths if re.fullmatch(r"components/[^/]+/__init__\.py", p)})


def main(limit):
    seen = {}
    for topic in TOPICS:
        url = f"https://api.github.com/search/repositories?q=topic:{topic}+pushed:>2025-12-29&sort=stars&per_page=100"
        for repo in api(url)["items"]:
            if not (repo["fork"] or repo["archived"]):
                seen[repo["full_name"]] = repo
    picked, skipped = [], []
    for repo in sorted(seen.values(), key=lambda r: (-r["stargazers_count"], r["full_name"])):
        if len(picked) == limit:
            break
        name = repo["full_name"]
        if sum(p["repo"].split("/")[0] == name.split("/")[0] for p in picked) == PER_OWNER:
            skipped.append([name, "owner already sampled"])
            continue
        branch = urllib.request.quote(repo["default_branch"])
        sha = api(f"https://api.github.com/repos/{name}/commits/{branch}")["sha"]
        paths = tree(name, sha)
        components = component_names(paths)
        if not components:
            skipped.append([name, "no components/ directory"])
            continue
        examples = candidates(name, sha, paths)
        if not examples:
            skipped.append([name, "no complete example"])
            continue
        picked.append({"id": name.replace("/", "__"), "repo": name, "sha": sha, "example": examples[0], "examples": examples,
                       "components": components, "stars": repo["stargazers_count"]})
        print(name, example, file=sys.stderr)
    out = Path(__file__).resolve().parents[1] / "data"
    out.mkdir(exist_ok=True)
    (out / "components.json").write_text(json.dumps(picked, indent=1) + "\n")
    (out / "skipped.json").write_text(json.dumps(skipped, indent=1) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["backfill"]:
        backfill()
    else:
        main(int(sys.argv[1]) if len(sys.argv) > 1 else 30)

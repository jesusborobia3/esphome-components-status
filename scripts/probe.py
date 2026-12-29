"""Compile one component's example with the installed ESPHome.

Runs third-party code: only use it in a throwaway CI job with no token and no secrets.
"""
import base64
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class Tagged:
    def __init__(self, tag, value):
        self.tag, self.value = tag, value


class Loader(yaml.SafeLoader):
    pass


class Dumper(yaml.SafeDumper):
    pass


def _construct(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return Tagged("!" + suffix, value)


def _represent(dumper, data):
    if isinstance(data.value, str):
        return dumper.represent_scalar(data.tag, data.value)
    if isinstance(data.value, list):
        return dumper.represent_sequence(data.tag, data.value)
    return dumper.represent_mapping(data.tag, data.value)


Loader.add_multi_constructor("!", _construct)
Dumper.add_representer(Tagged, _represent)


def dummy_secret(name):
    low = name.lower()
    if "mac" in low:
        return "AA:BB:CC:DD:EE:FF"
    if "encrypt" in low or "key" in low:
        return base64.b64encode(bytes(range(32))).decode()
    if "port" in low:
        return "1883"
    if "ip" in low.split("_"):
        return "192.168.1.50"
    return "dummy-value-123"


def secrets_for(texts):
    """A dummy value for every !secret name; API encryption keys have to be base64 whatever they are called."""
    names, keys = set(), set()
    for text in texts:
        names.update(re.findall(r"!secret\s+['\"]?([\w-]+)", text))
        keys.update(re.findall(r"^\s*key:\s*!secret\s+['\"]?([\w-]+)", text, re.M))
    return {n: dummy_secret("key" if n in keys else n) for n in sorted(names)}


def rewrite(text, components_dir):
    """Point external_components at the checked-out sources."""
    config = yaml.load(text, Loader=Loader)
    config["external_components"] = [{"source": {"type": "local", "path": str(components_dir)}}]
    return yaml.dump(config, Dumper=Dumper, sort_keys=False, allow_unicode=True)


def error_excerpt(output):
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", l).rstrip() for l in output.splitlines()]
    # ESPHome's framework checkout prints this "fatal:" on successful builds too.
    lines = [l for l in lines if "gitfile does not point to a valid repository" not in l]
    for pattern in (r"\berror:|undefined reference", r"Failed config|Error:|fatal:|\[FAILED\]|\berror\b"):
        hits = [i for i, l in enumerate(lines) if re.search(pattern, l, re.I)]
        if hits:
            return "\n".join(lines[hits[0]:hits[0] + 8])[:1500]
    return "\n".join(lines[-8:])[:1500]


def run(cmd, cwd):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace", timeout=1500)
    print(proc.stdout[-20000:], proc.stderr[-20000:], sep="\n")
    return proc.returncode, proc.stdout + "\n" + proc.stderr


def main(component_id, repo_dir):
    entry = next(c for c in json.loads((ROOT / "data/components.json").read_text()) if c["id"] == component_id)
    repo = Path(repo_dir).resolve()
    example = repo / entry["example"]
    found = secrets_for(p.read_text(errors="replace") for p in repo.rglob("*.y*ml"))
    secrets = yaml.safe_dump(found) if found else "{}\n"
    (example.parent / "secrets.yaml").write_text(secrets)
    target = example.parent / "zz_probe.yaml"
    target.write_text(rewrite(example.read_text(), repo / "components"))
    result = {"id": component_id, "stage": "config", "ok": False, "error": ""}
    for stage in ("config", "compile"):
        result["stage"] = stage
        try:
            code, output = run(["esphome", stage, target.name], example.parent)
        except subprocess.TimeoutExpired:
            result["error"] = "timeout"
            break
        if code:
            result["error"] = error_excerpt(output)
            break
    else:
        result["ok"] = True
    return result


if __name__ == "__main__":
    out = Path(sys.argv[3])
    try:
        result = main(sys.argv[1], sys.argv[2])
    except Exception as exc:  # the probe itself failed: say so instead of blaming the component
        result = {"id": sys.argv[1], "stage": "prepare", "ok": False, "error": repr(exc)[:500]}
    out.write_text(json.dumps(result) + "\n")

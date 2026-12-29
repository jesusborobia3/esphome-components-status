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
    if "uuid" in low or "sensor_id" in low:
        return "12345678-1234-1234-1234-123456789abc"
    if "public_key" in low:
        return "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHR4f"
    if "handshake" in low:
        return "0a1b2c3d"
    if "aes" in low:
        return "0123456789abcdef0123456789abcdef"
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


def fill_placeholders(text):
    """Give obvious placeholders ("58:2D:34:XX:XX:XX", an empty SSID) a valid value."""
    text = re.sub(r"\b(?:[0-9A-Fa-fXx]{2}:){5}[0-9A-Fa-fXx]{2}\b",
                  lambda m: m[0].replace("X", "A").replace("x", "a"), text)
    return re.sub(r"""^(\s*ssid:\s*)(''|"")[ \t]*$""", r"\1'dummy-ssid'", text, flags=re.M)


def other_sources(entries, own_names):
    """External sources the example needs for components this repo does not have (they list them)."""
    kept = []
    for entry in entries if isinstance(entries, list) else []:
        listed = entry.get("components") if isinstance(entry, dict) else None
        if isinstance(listed, list):
            others = [n for n in listed if n not in own_names]
            if others:
                kept.append({**entry, "components": others})
    return kept


def rewrite(text, components_dir, own_names=()):
    """Point external_components at the checked-out sources."""
    config = yaml.load(fill_placeholders(text), Loader=Loader)
    local = {"source": {"type": "local", "path": str(components_dir)}}
    config["external_components"] = [local] + other_sources(config.get("external_components"), own_names)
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


def probe_example(repo, example, own_names):
    """config, then compile, of one example. Never raises."""
    result = {"example": example, "stage": "prepare", "ok": False, "error": ""}
    try:
        source = repo / example
        target = source.parent / "zz_probe.yaml"
        target.write_text(rewrite(source.read_text(), repo / "components", own_names))
        found = secrets_for(p.read_text(errors="replace") for p in repo.rglob("*.y*ml"))
        (source.parent / "secrets.yaml").write_text(yaml.safe_dump(found) if found else "{}\n")
        for stage in ("config", "compile"):
            result["stage"] = stage
            try:
                code, output = run(["esphome", stage, target.name], source.parent)
            except subprocess.TimeoutExpired:
                result["error"] = "timeout"
                return result
            if code:
                result["error"] = error_excerpt(output)
                return result
        result["ok"] = True
    except Exception as exc:  # the probe itself failed: say so instead of blaming the component
        result["error"] = repr(exc)[:500]
    return result


def main(component_id, repo_dir):
    """Try the examples in order until one gets past configuration."""
    entry = next(c for c in json.loads((ROOT / "data/components.json").read_text()) if c["id"] == component_id)
    repo = Path(repo_dir).resolve()
    tries = []
    for example in entry.get("examples") or [entry["example"]]:
        tries.append(probe_example(repo, example, entry["components"]))
        if tries[-1]["stage"] == "compile":
            break
    return {"id": component_id, "tries": tries}


if __name__ == "__main__":
    out = Path(sys.argv[3])
    try:
        result = main(sys.argv[1], sys.argv[2])
    except Exception as exc:
        result = {"id": sys.argv[1], "tries": [{"example": "", "stage": "prepare", "ok": False,
                                                "error": repr(exc)[:500]}]}
    out.write_text(json.dumps(result) + "\n")

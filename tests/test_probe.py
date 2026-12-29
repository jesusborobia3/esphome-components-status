import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect  # noqa: E402

try:
    import probe  # needs PyYAML
except ImportError:
    probe = None

CONFIG = """esphome:
  name: x
esp32:
  board: esp32dev
external_components:
  - source: github://a/b
wifi:
  password: !secret wifi_password
"""


class CollectTest(unittest.TestCase):
    def test_device_config(self):
        self.assertTrue(collect.is_device_config(CONFIG))
        self.assertFalse(collect.is_device_config("esphome:\n  name: x\n"))

    def test_component_names(self):
        paths = ["components/a/__init__.py", "components/a/sensor/__init__.py", "src/b/__init__.py"]
        self.assertEqual(collect.component_names(paths), ["a"])

    def test_shallow_example_first(self):
        self.assertEqual(sorted(["x/y/a.yaml", "my-example.yaml", "a.yaml"], key=collect.rank_example)[0],
                         "my-example.yaml")


@unittest.skipUnless(probe, "PyYAML not installed")
class ProbeTest(unittest.TestCase):
    def test_rewrite_keeps_tags(self):
        out = probe.rewrite(CONFIG, Path("/r/components"))
        self.assertIn("!secret 'wifi_password'", out)
        self.assertIn("path: /r/components", out)
        self.assertNotIn("github://a/b", out)

    def test_error_excerpt(self):
        self.assertTrue(probe.error_excerpt("ok\nfoo.cpp:1: error: bad\nmore").startswith("foo.cpp:1: error"))

    def test_error_excerpt_prefers_compiler_error(self):
        out = "fatal: gitfile does not point to a valid repository: x\nFailed to foo\nfoo.cpp:1: error: bad"
        self.assertTrue(probe.error_excerpt(out).startswith("foo.cpp:1"))


if __name__ == "__main__":
    unittest.main()

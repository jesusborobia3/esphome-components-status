import sys
import unittest
import xml.dom.minidom
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import plan  # noqa: E402
import report  # noqa: E402

import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("web", Path(__file__).resolve().parents[1] / "scripts/site.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)

OK = {"ok": True, "stage": "compile", "error": ""}
OWN = {"ok": False, "stage": "compile",
       "error": "/w/.esphome/build/x/src/esphome/components/i2s/i2s.h:4:10: fatal error: driver/i2s.h: No such file"}
EXAMPLE = {"ok": False, "stage": "config", "error": "Failed config\nSSID can't be empty."}


class Classify(unittest.TestCase):
    def test_statuses(self):
        names = ["i2s"]
        self.assertEqual(report.classify(OK, OK, names), "builds")
        self.assertEqual(report.classify(OK, OWN, names), "broke")
        self.assertEqual(report.classify(OK, EXAMPLE, names), "broke")
        self.assertEqual(report.classify(EXAMPLE, OK, names), "needs-new")
        self.assertEqual(report.classify(OWN, OWN, names), "broken")
        self.assertEqual(report.classify(EXAMPLE, EXAMPLE, names), "unclear")
        self.assertEqual(report.classify(OWN, OWN, ["other"]), "unclear")
        self.assertEqual(report.classify(OK, {"ok": False, "stage": "prepare", "error": "x"}, names), "unclear")
        self.assertEqual(report.classify(OK, {**OWN, "error": "timeout"}, names), "unclear")
        self.assertEqual(report.classify(None, OK, names), "missing")

    def test_events_only_on_change(self):
        a = [{"id": "a", "repo": "o/a", "status": "builds"}]
        b = [{"id": "a", "repo": "o/a", "status": "broke"}]
        self.assertEqual(report.events([], b, ["1", "2"], "2026-12-29"), [])
        self.assertEqual(report.events(a, a, ["1", "2"], "2026-12-29"), [])
        self.assertEqual(report.events(a, b, ["1", "2"], "2026-12-29")[0]["to"], "broke")


class Pair(unittest.TestCase):
    def test_same_example_on_both_sides(self):
        t = lambda name, r: {"example": name, **r}
        both = ["a", "b"]
        # The first example is bad on both releases, the second one works.
        got = report.pair([t("a", EXAMPLE), t("b", OK)], [t("a", EXAMPLE), t("b", OK)], both)
        self.assertEqual(got[0], "b")
        # The new release rejects the first example and moves on: still compare the one that used to build.
        got = report.pair([t("a", OK)], [t("a", EXAMPLE), t("b", OK)], both)
        self.assertEqual(report.classify(got[1], got[2], []), "broke")
        # Only the new release accepts the first example, the old one built the second.
        got = report.pair([t("a", EXAMPLE), t("b", OK)], [t("a", OK)], both)
        self.assertEqual(report.classify(got[1], got[2], []), "needs-new")
        self.assertEqual(report.pair(None, [t("a", OK)], both), (None, None, None))


class Plan(unittest.TestCase):
    def test_latest_two_stable_months(self):
        f = [{"yanked": False}]
        releases = {"2026.9.3": f, "2026.10.0": f, "2026.10.2": f, "2026.11.0b1": f, "2026.11.0": f,
                    "2026.11.9": [{"yanked": True}], "2027.1.0b2": f}
        self.assertEqual(plan.latest_two(releases), ["2026.10.2", "2026.11.0"])


class Web(unittest.TestCase):
    def test_page_escapes_and_feed_parses(self):
        row = {"id": "o__r", "repo": "o/r", "sha": "a" * 40, "example": "e.yaml", "components": ["i2s"],
               "status": "broke", "results": {"2": {**OWN, "error": "<script>x</script>"}}}
        html = web.page({"date": "2026-12-29", "versions": ["1", "2"], "rows": [row]})
        self.assertNotIn("<script>", html)
        self.assertIn("Broke with 2", html)
        event = {"id": "o__r", "repo": "o/<r>", "to": "broke", "versions": ["1", "2"], "date": "2026-12-29"}
        xml.dom.minidom.parseString(web.feed([event]))


if __name__ == "__main__":
    unittest.main()

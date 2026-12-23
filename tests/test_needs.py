import datetime
import re
import unittest

from helpers import ProjectCase, make_state, shipkit

BASE = {"xcode", "xcodegen", "github-cli", "developer-program", "agreements", "api-key", "distribution-certificate",
        "bundle-id", "app-record", "provisioning-profile", "github-repo", "release-secrets", "site", "privacy-manifest",
        "icon", "privacy-answers", "age-rating", "accessibility", "screenshots", "review-notes"}
IOS = {"ios-simulator"}
MAC = {"installer-certificate", "sandbox"}


def ids(**changes):
    return {need["id"] for need in shipkit.needs_for(make_state(**changes))}


class SampleIdeas(unittest.TestCase):
    def test_free_offline_timer_outside_europe(self):
        self.assertEqual(ids(eea=False), BASE | IOS)

    def test_icloud_notes_for_mac(self):
        self.assertEqual(ids(platform="macos", features=["icloud"]),
                         BASE | MAC | {"trader-status", "icloud-container", "cloudkit-production"})

    def test_paid_gemini_app_for_adults_in_europe(self):
        self.assertEqual(ids(price="paid", audience="adults", features=["ai-gemini"]),
                         BASE | IOS | {"trader-status", "paid-agreement", "small-business", "cloudflare", "gemini-key",
                                       "gemini-paid", "ai-consent"})

    def test_gemini_is_refused_when_children_may_use_the_app(self):
        for audience in ("kids", "everyone"):
            self.assertIn("gemini-age", ids(audience=audience, features=["ai-gemini"]))

    def test_choosing_in_app_purchase_adds_the_products(self):
        self.assertLessEqual({"iap-products", "paid-agreement"}, ids(price="iap"))


class Catalogue(unittest.TestCase):
    def test_every_entry_is_complete(self):
        known = {"always", "hosts", "regions:eea"}
        known |= {"platform:" + p for p in shipkit.PLATFORMS} | {"price:" + p for p in shipkit.PRICES}
        known |= {"audience:" + a for a in shipkit.AUDIENCES} | {"feature:" + f for f in shipkit.FEATURES}
        seen = set()
        for need in shipkit.catalogue():
            self.assertNotIn(need["id"], seen)
            seen.add(need["id"])
            self.assertTrue(need["title"] and need["steps"], need["id"])
            self.assertIn(need["by"], shipkit.STAGES)
            self.assertIn(need["who"], ("you", "shipkit"))
            for option in need["when"]:
                self.assertLessEqual(set(option.split("+")), known, need["id"])
            if "check" in need:
                self.assertTrue(callable(getattr(shipkit, "check_" + need["check"])))

    def test_every_feature_brings_at_least_one_need(self):
        plain = ids()
        for feature in shipkit.FEATURES:
            self.assertGreater(ids(features=[feature]), plain, feature)

    def test_facts_have_a_source_and_go_stale(self):
        text = (shipkit.ROOT / "catalog" / "claims.md").read_text()
        rows = [line for line in text.splitlines() if line.startswith("| `")]
        self.assertGreater(len(rows), 10)
        for row in rows:
            self.assertRegex(row, r"\| \d{4}-\d{2}-\d{2} \| \[.+\]\(https://.+\) \|$")
        self.assertEqual(shipkit.stale_claims(datetime.date(2027, 1, 1)), [])
        self.assertEqual(len(shipkit.stale_claims(datetime.date(2027, 6, 1))), len(rows))

    def test_sdk_rule_changes_in_april_2027(self):
        self.assertEqual(shipkit.minimum_ios_sdk(datetime.date(2027, 3, 31)), 26)
        self.assertEqual(shipkit.minimum_ios_sdk(datetime.date(2027, 4, 1)), 27)


class State(ProjectCase):
    def test_names(self):
        self.assertEqual(shipkit.module_name("quiet timer"), "QuietTimer")
        self.assertEqual(shipkit.module_name("2048 Cats"), "App2048Cats")
        with self.assertRaises(shipkit.ShipkitError):
            shipkit.module_name("猫")
        with self.assertRaises(shipkit.ShipkitError):
            make_state(bundle_id="nodots")

    def test_setup_gate_needs_every_build_need_settled(self):
        self.write_state()
        self.assertIn("Still open", self.cli("gate", "pass", "setup", code=1))
        for need in shipkit.open_needs(shipkit.load(self.root), "build"):
            self.cli("defer", need["id"], "--reason", "test")
        self.cli("gate", "pass", "setup")
        self.assertFalse(shipkit.gate_open(shipkit.load(self.root), "setup"))

    def test_deferring_a_gate_needs_a_reason(self):
        self.write_state()
        self.cli("gate", "defer", "mock", code=1)
        self.cli("gate", "defer", "mock", "--note", "no screens")

    def test_a_failed_check_keeps_a_deferral_and_reopens_done(self):
        state = make_state()
        shipkit.mark(state, "icon", "deferred", "later")
        shipkit.mark(state, "privacy-manifest", "done", "old")
        results = {}
        for name in ("icon", "privacy_manifest"):
            results[name] = getattr(shipkit, "check_" + name)(self.root, state)[0]
        self.assertEqual(results, {"icon": False, "privacy_manifest": False})
        original = shipkit.needs_for
        shipkit.needs_for = lambda s: [n for n in original(s) if n["id"] in ("icon", "privacy-manifest")]
        self.addCleanup(setattr, shipkit, "needs_for", original)
        shipkit.run_checks(self.root, state)
        self.assertEqual(state["needs"]["icon"]["status"], "deferred")
        self.assertEqual(state["needs"]["privacy-manifest"]["status"], "open")

    def test_account_ids_stay_out_of_the_project(self):
        self.write_state()
        self.cli("account", "--team", "TEAM123456", "--key", "KEY1234567", "--issuer", "abc")
        self.assertNotIn("TEAM123456", (self.root / "shipkit.json").read_text())
        path = self.config / "account.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_init_refuses_to_overwrite(self):
        arguments = ["init", "--idea", "x", "--name", "X", "--platform", "ios", "--bundle-id", "com.a.x", "--price", "free",
                     "--audience", "adults", "--eea", "no"]
        self.cli(*arguments)
        self.cli(*arguments, code=1)

    def test_changing_the_audience_settles_the_gemini_conflict(self):
        self.write_state(features=["ai-gemini"])
        self.assertIn("gemini-age", self.cli("needs"))
        self.cli("set", "audience", "adults")
        self.assertIsNone(re.search("gemini-age", self.cli("needs")))


if __name__ == "__main__":
    unittest.main()

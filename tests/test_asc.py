"""asc.py against a fake App Store Connect on this computer, with a throwaway key. Apple is never contacted."""
import base64
import contextlib
import hashlib
import http.server
import io
import json
import os
import pathlib
import subprocess
import threading
import unittest
import unittest.mock

from helpers import ProjectCase, ROOT, shipkit
import asc

KEY_ID = "TESTKEY123"
CERTIFICATE = b"pretend certificate"


class Apple(http.server.BaseHTTPRequestHandler):
    def answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        path = self.path.split("?")[0]
        self.server.calls.append((self.command, path, body, self.headers["Authorization"]))
        code, reply = self.server.replies.get((self.command, path), (200, {"data": []}))
        data = json.dumps(reply).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PATCH = answer

    def log_message(self, *_):
        pass


class AscCase(ProjectCase):
    def setUp(self):
        super().setUp()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Apple)
        self.server.calls, self.server.replies = [], {}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        home = self.root.parent / "home"
        keys = home / ".appstoreconnect" / "private_keys"
        keys.mkdir(parents=True)
        self.key = keys / ("AuthKey_%s.p8" % KEY_ID)
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", str(self.key)],
                       check=True, stderr=subprocess.DEVNULL)
        patch = unittest.mock.patch.dict(os.environ, {
            "HOME": str(home), "SHIPKIT_CONFIG": str(self.config), "SHIPKIT_TEST_API": "http://127.0.0.1:%d" % self.server.server_port})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("CLAUDECODE", None)
        self.config.mkdir()
        (self.config / "account.json").write_text(json.dumps({"teamId": "TEAM123456", "keyId": KEY_ID, "issuerId": "issuer"}))
        before = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, before)

    def asc(self, *arguments, code=0):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            result = asc.main(list(arguments))
        self.assertEqual(result, code, said.getvalue())
        return said.getvalue()

    def reply(self, method, path, data, code=200):
        self.server.replies[(method, path)] = (code, data if code >= 400 else {"data": data})

    def sent(self, method):
        return [(path, body) for verb, path, body, _ in self.server.calls if verb == method]


class SigningIn(AscCase):
    def test_token_has_a_valid_signature_and_a_short_life(self):
        made = asc.token({"keyId": KEY_ID, "issuerId": "issuer"}, self.key, now=1000)
        header, claims, signature = made.split(".")
        decode = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        self.assertEqual(json.loads(decode(header)), {"alg": "ES256", "kid": KEY_ID, "typ": "JWT"})
        self.assertEqual(json.loads(decode(claims)), {"iss": "issuer", "iat": 1000, "exp": 1600, "aud": "appstoreconnect-v1"})
        raw = decode(signature)
        self.assertEqual(len(raw), 64)

        def number(value):
            value = value.lstrip(b"\0") or b"\0"
            value = b"\0" + value if value[0] & 0x80 else value
            return b"\x02" + bytes([len(value)]) + value
        body = number(raw[:32]) + number(raw[32:])
        (self.root / "signature").write_bytes(b"\x30" + bytes([len(body)]) + body)
        subprocess.run(["openssl", "pkey", "-in", str(self.key), "-pubout", "-out", str(self.root / "public")], check=True)
        done = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(self.root / "public"), "-signature",
                               str(self.root / "signature")], input=(header + "." + claims).encode(), stdout=subprocess.PIPE)
        self.assertEqual(done.returncode, 0)

    def test_verify_remembers_the_key(self):
        state = self.write_state()
        self.assertFalse(shipkit.check_api_key(self.root, state)[0])
        self.asc("verify")
        self.assertTrue(shipkit.check_api_key(self.root, state)[0])

    def test_a_refused_key_is_explained(self):
        self.reply("GET", "/v1/apps", {"errors": [{"title": "NOT_AUTHORIZED", "detail": "Bad token."}]}, 401)
        said = self.asc("verify", code=1)
        self.assertIn("Bad token.", said)
        self.assertIn("issuer ID", said)

    def test_the_token_goes_nowhere_but_apple(self):
        with unittest.mock.patch.dict(os.environ, {"SHIPKIT_TEST_API": "https://evil.example"}):
            self.asc("verify", code=1)
        self.assertEqual(self.server.calls, [])


class Changes(AscCase):
    def test_dry_runs_contact_nobody(self):
        self.write_state(features=["icloud"])
        self.assertIn("ICLOUD", self.asc("bundle-id", "--dry-run"))
        self.asc("profile", "--dry-run")
        self.assertEqual(self.server.calls, [])

    def test_bundle_id_is_registered_with_its_capabilities(self):
        self.write_state(features=["icloud", "accounts", "ai-ondevice"])
        self.reply("GET", "/v1/bundleIds", [{"id": "other", "attributes": {"identifier": "com.example.QuietTimer.widget"}}])
        self.reply("POST", "/v1/bundleIds", {"id": "B1", "attributes": {"identifier": "com.example.QuietTimer"}})
        self.reply("GET", "/v1/bundleIds/B1/bundleIdCapabilities", [{"attributes": {"capabilityType": "APPLE_ID_AUTH"}}])
        self.asc("bundle-id")
        posted = self.sent("POST")
        self.assertEqual(posted[0][1]["data"]["attributes"], {"identifier": "com.example.QuietTimer", "name": "Quiet Timer", "platform": "IOS"})
        self.assertEqual([body["data"]["attributes"]["capabilityType"] for _, body in posted[1:]], ["ICLOUD"])
        needs = shipkit.load(self.root)["needs"]
        self.assertEqual((needs["bundle-id"]["status"], needs["sign-in-apple"]["status"]), ("done", "done"))

    def test_profile_uses_the_certificate_in_this_keychain(self):
        state = self.write_state(platform="macos")
        self.reply("GET", "/v1/bundleIds", [{"id": "B1", "attributes": {"identifier": "com.example.QuietTimer"}}])
        content = lambda data: {"certificateContent": base64.b64encode(data).decode()}
        self.reply("GET", "/v1/certificates", [{"id": "elsewhere", "attributes": content(b"x")}, {"id": "here", "attributes": content(CERTIFICATE)}])
        self.reply("POST", "/v1/profiles", {"attributes": {"profileContent": base64.b64encode(b"PROFILE").decode(), "expirationDate": "2027-12-23T00:00:00"}})
        with unittest.mock.patch.object(asc, "keychain_hashes", return_value={hashlib.sha1(CERTIFICATE).hexdigest().upper()}):
            self.asc("profile")
        data = self.sent("POST")[0][1]["data"]
        self.assertEqual(data["attributes"]["profileType"], "MAC_APP_STORE")
        self.assertEqual([item["id"] for item in data["relationships"]["certificates"]["data"]], ["here"])
        path = shipkit.profile_path(state)
        self.assertEqual((path.read_bytes(), path.stat().st_mode & 0o777), (b"PROFILE", 0o600))

    def test_claude_cannot_change_the_account_unasked(self):
        self.write_state()
        os.environ["CLAUDECODE"] = "1"
        for command in ("bundle-id", "profile"):
            self.assertIn("has to be asked", self.asc(command, code=1))
        self.assertEqual(self.server.calls, [])

    def test_missing_app_record_says_what_to_do(self):
        self.write_state()
        self.assertIn("App Store Connect website", self.asc("app", code=1))


class Listing(AscCase):
    def setUp(self):
        super().setUp()
        self.write_state()
        shipkit.render(ROOT / "templates" / "app" / "docs", self.root / "docs", shipkit.load(self.root))

    def fill_in(self, **changes):
        listing, notes = self.root / "docs/listing.md", self.root / "docs/review-notes.md"
        text = listing.read_text()
        for heading in ("Support URL", "Privacy policy URL"):
            text = text.replace("## %s\n\n[TODO]" % heading, "## %s\n\nhttps://example.com/x" % heading)
        text = text.replace("[TODO: comma separated, no spaces, without words already in the name]", changes.get("keywords", "focus,calm"))
        listing.write_text(text.replace("[TODO]", "Some text"))
        notes.write_text(notes.read_text().replace("[TODO", "[ok"))

    def app(self, versions):
        self.reply("GET", "/v1/apps", [{"id": "A", "attributes": {"bundleId": "com.example.QuietTimer", "name": "Q", "primaryLocale": "en-US"}}])
        self.reply("GET", "/v1/apps/A/appStoreVersions", versions)
        self.reply("GET", "/v1/appStoreVersions/V/appStoreVersionLocalizations", [
            {"id": "FR", "attributes": {"locale": "fr-FR"}}, {"id": "EN", "attributes": {"locale": "en-US"}}])
        self.reply("GET", "/v1/apps/A/appInfos", [{"id": "I", "attributes": {"state": "PREPARE_FOR_SUBMISSION"}}])
        self.reply("GET", "/v1/appInfos/I/appInfoLocalizations", [{"id": "IEN", "attributes": {"locale": "en-US"}}])
        self.reply("GET", "/v1/appStoreVersions/V/appStoreReviewDetail", {"id": "D"})

    def test_the_blank_template_is_refused(self):
        said = self.asc("listing", "--dry-run", code=1)
        self.assertIn("Description is not filled in", said)
        self.assertIn("review notes", said)

    def test_limits(self):
        self.fill_in(keywords="k" * 101)
        self.assertIn("Keywords is 101 characters", self.asc("listing", "--dry-run", code=1))

    def test_first_version_is_sent_without_whats_new(self):
        self.fill_in()
        self.app([{"id": "V", "attributes": {"appVersionState": "PREPARE_FOR_SUBMISSION"}}])
        self.asc("listing")
        sent = dict(self.sent("PATCH"))
        text = sent["/v1/appStoreVersionLocalizations/EN"]["data"]["attributes"]
        self.assertEqual(text["keywords"], "focus,calm")
        self.assertNotIn("whatsNew", text)
        self.assertNotIn("marketingUrl", text)
        self.assertEqual(sent["/v1/appInfoLocalizations/IEN"]["data"]["attributes"]["name"], "Quiet Timer")
        self.assertIn("HOW TO REVIEW IT", sent["/v1/appStoreReviewDetails/D"]["data"]["attributes"]["notes"])
        self.assertEqual(len(sent), 3)

    def test_an_update_includes_whats_new_and_a_live_version_is_never_edited(self):
        self.fill_in()
        live = {"id": "OLD", "attributes": {"appVersionState": "READY_FOR_DISTRIBUTION"}}
        self.app([live])
        self.assertIn("No version is open", self.asc("listing", code=1))
        self.app([live, {"id": "V", "attributes": {"appVersionState": "PREPARE_FOR_SUBMISSION"}}])
        self.asc("listing")
        self.assertIn("whatsNew", dict(self.sent("PATCH"))["/v1/appStoreVersionLocalizations/EN"]["data"]["attributes"])


if __name__ == "__main__":
    unittest.main()

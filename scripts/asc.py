#!/usr/bin/env python3
"""A small App Store Connect client: only what shipkit needs, with the standard library and openssl.

    asc.py verify               test the key (read only)
    asc.py app                  find the app record (read only)
    asc.py builds               recent builds and their state (read only)
    asc.py bundle-id [--dry-run]   register the bundle ID and switch on its capabilities
    asc.py profile [--dry-run]     make and download an App Store profile
    asc.py listing [--dry-run]     send docs/listing.md and the review notes

The private key is only ever read by openssl. Nothing here deletes anything or submits an app for review.
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import shipkit  # noqa: E402
from shipkit import ShipkitError  # noqa: E402

API = "https://api.appstoreconnect.apple.com"
PLATFORM = {"ios": "IOS", "macos": "MAC_OS"}
PROFILE_TYPE = {"ios": "IOS_APP_STORE", "macos": "MAC_APP_STORE"}
CAPABILITIES = {
    "icloud": ("ICLOUD", [{"key": "ICLOUD_VERSION", "options": [{"key": "XCODE_6"}]}]),
    "push": ("PUSH_NOTIFICATIONS", []),
    "accounts": ("APPLE_ID_AUTH", [{"key": "APPLE_ID_AUTH_APP_CONSENT", "options": [{"key": "PRIMARY_APP_CONSENT"}]}]),
}
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}
# Heading in docs/listing.md: (API field, longest allowed, required)
VERSION_FIELDS = {
    "Promotional text": ("promotionalText", 170, False),
    "Description": ("description", 4000, True),
    "Keywords": ("keywords", 100, True),
    "Support URL": ("supportUrl", None, True),
    "Marketing URL": ("marketingUrl", None, False),
    "What's new": ("whatsNew", 4000, False),
}
APP_FIELDS = {
    "Name": ("name", 30, True),
    "Subtitle": ("subtitle", 30, False),
    "Privacy policy URL": ("privacyPolicyUrl", None, True),
}


# ---------------------------------------------------------------- signing in

def raw_signature(der):
    """openssl writes an ECDSA signature as DER; a web token wants the two 32-byte numbers side by side."""
    if len(der) < 8 or der[0] != 0x30:
        raise ShipkitError("openssl returned an unexpected signature.")
    position, numbers = 2, []
    for _ in range(2):
        if der[position] != 0x02:
            raise ShipkitError("openssl returned an unexpected signature.")
        length = der[position + 1]
        value = der[position + 2: position + 2 + length].lstrip(b"\0")
        if len(value) > 32:
            raise ShipkitError("This is not an App Store Connect key (it should be a P-256 key).")
        numbers.append(value.rjust(32, b"\0"))
        position += 2 + length
    return b"".join(numbers)


def token(details, key, now=None):
    def part(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    now = int(now or time.time())
    header = {"alg": "ES256", "kid": details["keyId"], "typ": "JWT"}
    claims = {"iss": details["issuerId"], "iat": now, "exp": now + 600, "aud": "appstoreconnect-v1"}
    unsigned = b".".join(part(json.dumps(piece, separators=(",", ":")).encode()) for piece in (header, claims))
    done = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)], input=unsigned,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise ShipkitError("openssl could not sign with %s. Is it the file Apple gave you?" % key)
    return (unsigned + b"." + part(raw_signature(done.stdout))).decode()


class Client:
    def __init__(self):
        details = shipkit.account()
        missing = [name for name in ("keyId", "issuerId") if not details.get(name)]
        if missing:
            raise ShipkitError("Save the key first: shipkit.py account --team … --key … --issuer …")
        key = shipkit.key_path(details)
        if not key:
            raise ShipkitError("AuthKey_%s.p8 is not in ~/.appstoreconnect/private_keys." % details["keyId"])
        base = os.environ.get("SHIPKIT_TEST_API", API)
        if base != API and not base.startswith("http://127.0.0.1:"):
            raise ShipkitError("SHIPKIT_TEST_API is for tests on this computer only.")
        self.base, self.details, self.token = base, details, token(details, key)

    def call(self, method, path, body=None, **query):
        url = self.base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        request = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json", "User-Agent": "shipkit"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read()
                return json.loads(data) if data else {}
        except urllib.error.HTTPError as error:
            raise ShipkitError(explain(error.code, error.read()))
        except urllib.error.URLError as error:
            raise ShipkitError("Could not reach App Store Connect: %s" % error.reason)

    def get(self, path, **query):
        return self.call("GET", path, **query).get("data") or []


def explain(code, body):
    try:
        errors = ["%s %s" % (item.get("title", ""), item.get("detail", "")) for item in json.loads(body)["errors"]]
    except (ValueError, KeyError, TypeError):
        errors = []
    hint = {401: " Check the key ID and issuer ID, and that the key was not revoked.",
            403: " The key's role may be too low, or an agreement needs signing in App Store Connect > Business."}.get(code, "")
    return "Apple answered %d. %s%s" % (code, " ".join(errors).strip(), hint)


# ---------------------------------------------------------------- commands

def record(root, state, *needs):
    for need, note in needs:
        shipkit.mark(state, need, "done", note)
    shipkit.save(root, state)


def cmd_verify(args):
    client = Client()
    apps = client.get("/v1/apps", limit=1)
    details = dict(client.details, verifiedKeyId=client.details["keyId"])
    (shipkit.config_dir() / "account.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    print("The key works." + (" It can see your apps." if apps else " There are no apps in the account yet."))


def find_app(client, state):
    wanted = state["app"]["bundleId"]
    for app in client.get("/v1/apps", **{"filter[bundleId]": wanted}):
        if app["attributes"]["bundleId"] == wanted:
            return app
    raise ShipkitError("There is no app record for %s yet. Create it on the App Store Connect website: Apps > + > New App." % wanted)


def cmd_app(args):
    root, state = shipkit.require()
    app = find_app(Client(), state)
    record(root, state, ("app-record", app["attributes"]["name"]))
    print("Found \"%s\"." % app["attributes"]["name"])


def cmd_builds(args):
    root, state = shipkit.require()
    client = Client()
    app = find_app(client, state)
    builds = client.get("/v1/builds", **{"filter[app]": app["id"], "sort": "-uploadedDate", "limit": 5})
    for build in builds:
        about = build["attributes"]
        print("%s  %s  uploaded %s%s" % (about["version"], about["processingState"], about["uploadedDate"],
                                         "  EXPIRED" if about.get("expired") else ""))
    if not builds:
        print("No builds yet. A new upload can take a while to appear.")


def find_bundle(client, identifier):
    # Apple's filter also returns IDs that merely start the same way.
    for bundle in client.get("/v1/bundleIds", **{"filter[identifier]": identifier, "limit": 200}):
        if bundle["attributes"]["identifier"] == identifier:
            return bundle
    return None


def cmd_bundle_id(args):
    root, state = shipkit.require()
    app = state["app"]
    wanted = [CAPABILITIES[name] for name in state["features"] if name in CAPABILITIES]
    print("Bundle ID %s with: %s" % (app["bundleId"], ", ".join(name for name, _ in wanted) or "no extra capabilities"))
    if args.dry_run:
        return
    shipkit.must_be_asked(root, "bundle-id", "asc.py")
    client = Client()
    bundle = find_bundle(client, app["bundleId"])
    if bundle:
        print("It is already registered.")
    else:
        name = re.sub(r"[^A-Za-z0-9 ]", "", app["name"]).strip() or app["module"]
        bundle = client.call("POST", "/v1/bundleIds", {"data": {"type": "bundleIds", "attributes": {
            "identifier": app["bundleId"], "name": name, "platform": PLATFORM[app["platform"]]}}})["data"]
        print("Registered.")
    have = {item["attributes"]["capabilityType"] for item in client.get("/v1/bundleIds/%s/bundleIdCapabilities" % bundle["id"])}
    for name, settings in wanted:
        if name in have:
            continue
        attributes = {"capabilityType": name}
        if settings:
            attributes["settings"] = settings
        client.call("POST", "/v1/bundleIdCapabilities", {"data": {"type": "bundleIdCapabilities", "attributes": attributes,
                    "relationships": {"bundleId": {"data": {"type": "bundleIds", "id": bundle["id"]}}}}})
        print("Switched on %s." % name)
    done = [("bundle-id", app["bundleId"])]
    if "accounts" in state["features"]:
        done.append(("sign-in-apple", "capability on"))
    record(root, state, *done)
    if "icloud" in state["features"]:
        print("The iCloud container still has to be made and attached on the website.")


def keychain_hashes():
    out = subprocess.run(["security", "find-identity", "-v", "-p", "codesigning"], stdout=subprocess.PIPE).stdout.decode()
    return {match.upper() for match in re.findall(r"\b([0-9A-Fa-f]{40})\b", out)}


def cmd_profile(args):
    root, state = shipkit.require()
    app = state["app"]
    print("App Store profile for %s (%s)" % (app["bundleId"], PROFILE_TYPE[app["platform"]]))
    if args.dry_run:
        return
    shipkit.must_be_asked(root, "profile", "asc.py")
    client = Client()
    bundle = find_bundle(client, app["bundleId"])
    if not bundle:
        raise ShipkitError("Register the bundle ID first: asc.py bundle-id")
    mine = keychain_hashes()
    certificates = [item for item in client.get("/v1/certificates", **{"filter[certificateType]": "DISTRIBUTION", "limit": 200})
                    if hashlib.sha1(base64.b64decode(item["attributes"]["certificateContent"])).hexdigest().upper() in mine]
    if not certificates:
        raise ShipkitError("None of the account's Apple Distribution certificates is in this Mac's keychain.")
    # Names must be unique. An older profile is left alone, because another computer may still use it.
    name = "shipkit %s %s" % (app["bundleId"], datetime.datetime.now().strftime("%Y-%m-%d %H%M%S"))
    made = client.call("POST", "/v1/profiles", {"data": {"type": "profiles", "attributes": {
        "name": name, "profileType": PROFILE_TYPE[app["platform"]]}, "relationships": {
        "bundleId": {"data": {"type": "bundleIds", "id": bundle["id"]}},
        "certificates": {"data": [{"type": "certificates", "id": certificates[0]["id"]}]}}}})["data"]
    path = shipkit.profile_path(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(base64.b64decode(made["attributes"]["profileContent"]))
    path.chmod(0o600)
    record(root, state, ("provisioning-profile", "expires " + made["attributes"]["expirationDate"][:10]))
    print("Saved %s. If GitHub builds releases, run scripts/setup-secrets.sh again." % path)


def read_listing(root):
    """The text under each heading of docs/listing.md, and the marked part of the review notes. Raises on anything unfinished."""
    text = (root / "docs" / "listing.md").read_text(encoding="utf-8").split("\n---\n")[0]
    sections = {}
    for block in re.split(r"(?m)^## ", text)[1:]:
        heading, _, body = block.partition("\n")
        sections[re.sub(r"\s*\(\d+\)\s*$", "", heading).strip()] = body.strip()
    problems, groups = [], []
    for fields in (VERSION_FIELDS, APP_FIELDS):
        values = {}
        for heading, (field, limit, required) in fields.items():
            value = sections.get(heading, "")
            if "[TODO" in value or (required and not value):
                problems.append("%s is not filled in" % heading)
            elif limit and len(value) > limit:
                problems.append("%s is %d characters; the limit is %d" % (heading, len(value), limit))
            elif field.endswith("Url") and value and not value.startswith("https://"):
                problems.append("%s must start with https://" % heading)
            elif value:
                values[field] = value
        groups.append(values)
    notes = re.search(r"<!-- notes:start -->(.*?)<!-- notes:end -->",
                      (root / "docs" / "review-notes.md").read_text(encoding="utf-8"), re.S)
    notes = notes.group(1).strip() if notes else ""
    if not notes or "[TODO" in notes:
        problems.append("the review notes are not filled in")
    elif len(notes.encode()) > 4000:
        problems.append("the review notes are over 4000 bytes")
    if problems:
        raise ShipkitError("Finish the text first:\n  - " + "\n  - ".join(problems))
    return groups[0], groups[1], notes


def editable(items):
    for item in items:
        about = item["attributes"]
        if (about.get("appVersionState") or about.get("appStoreState") or about.get("state")) in EDITABLE:
            return item
    return None


def cmd_listing(args):
    root, state = shipkit.require()
    version_text, app_text, notes = read_listing(root)
    for field, value in dict(app_text, **version_text).items():
        print("%-17s %s" % (field, value if len(value) < 90 else value[:87].replace("\n", " ") + "..."))
    print("%-17s %d characters" % ("review notes", len(notes)))
    if args.dry_run:
        return
    shipkit.must_be_asked(root, "listing", "asc.py")
    client = Client()
    app = find_app(client, state)
    locale = app["attributes"]["primaryLocale"]
    versions = client.get("/v1/apps/%s/appStoreVersions" % app["id"], **{"filter[platform]": PLATFORM[state["app"]["platform"]]})
    version = editable(versions)
    if not version:
        raise ShipkitError("No version is open for editing. Add one on the App Store Connect website first.")
    if len(versions) == 1:
        version_text.pop("whatsNew", None)  # Apple refuses this field on an app's first version.

    def update(kind, listed_at, values):
        for item in client.get(listed_at):
            if item["attributes"]["locale"] == locale:
                client.call("PATCH", "/v1/%s/%s" % (kind, item["id"]), {"data": {"type": kind, "id": item["id"], "attributes": values}})
                return
        raise ShipkitError("App Store Connect has no %s text to update for %s." % (locale, kind))

    update("appStoreVersionLocalizations", "/v1/appStoreVersions/%s/appStoreVersionLocalizations" % version["id"], version_text)
    info = editable(client.get("/v1/apps/%s/appInfos" % app["id"]))
    if info:
        update("appInfoLocalizations", "/v1/appInfos/%s/appInfoLocalizations" % info["id"], app_text)
    else:
        print("The name, subtitle and privacy policy address are locked right now, so they were not changed.")
    detail = client.call("GET", "/v1/appStoreVersions/%s/appStoreReviewDetail" % version["id"]).get("data")
    if detail:
        client.call("PATCH", "/v1/appStoreReviewDetails/" + detail["id"], {"data": {
            "type": "appStoreReviewDetails", "id": detail["id"], "attributes": {"notes": notes}}})
    else:
        client.call("POST", "/v1/appStoreReviewDetails", {"data": {"type": "appStoreReviewDetails", "attributes": {"notes": notes},
                    "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": version["id"]}}}}})
    print("Sent. Nothing was submitted for review.")


COMMANDS = {"verify": cmd_verify, "app": cmd_app, "builds": cmd_builds, "bundle-id": cmd_bundle_id, "profile": cmd_profile,
            "listing": cmd_listing}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="asc.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--dry-run", action="store_true", help="show what would be sent, without contacting Apple")
    args = parser.parse_args(argv)
    if args.dry_run and args.command in ("verify", "app", "builds"):
        parser.error("%s only reads, so it has no dry run" % args.command)
    try:
        COMMANDS[args.command](args)
    except ShipkitError as error:
        print("shipkit: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

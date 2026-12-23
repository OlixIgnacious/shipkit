#!/usr/bin/env python3
"""shipkit's state and needs engine. Standard library only; works on the Python 3.9 that ships with Xcode.

State lives in shipkit.json at the root of the app's folder. It never holds secrets. Account identifiers shared by
every app (team, key ID, issuer ID) live in ~/.config/shipkit/account.json.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE = "shipkit.json"
PLATFORMS = ("ios", "macos")
PRICES = ("free", "paid", "iap")
AUDIENCES = ("adults", "everyone", "kids")
FEATURES = {
    "icloud": "Sync through the person's own iCloud",
    "push": "Push notifications sent from a server (local reminders do not count)",
    "accounts": "Sign in",
    "purchases": "In-app purchases",
    "backend-cloudflare": "A small server on Cloudflare Workers",
    "backend-supabase": "Shared data on Supabase",
    "ai-ondevice": "Apple's on-device model",
    "ai-pcc": "Apple's models on Private Cloud Compute",
    "ai-gemini": "Google Gemini, called through a Worker",
}
GATES = ("research", "setup", "mock")
STAGES = ("build", "ship", "submit")


class ShipkitError(Exception):
    pass


# ---------------------------------------------------------------- state

def today():
    return datetime.date.today().isoformat()


def config_dir():
    return pathlib.Path(os.environ.get("SHIPKIT_CONFIG", pathlib.Path.home() / ".config" / "shipkit"))


def find_root(start=None):
    """The nearest folder at or above `start` that holds shipkit.json, or None."""
    here = pathlib.Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / STATE).is_file():
            return folder
    return None


def load(root):
    try:
        return json.loads((pathlib.Path(root) / STATE).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ShipkitError("%s is not valid JSON: %s" % (STATE, error))


def save(root, state):
    path = pathlib.Path(root) / STATE
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def account():
    path = config_dir() / "account.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def module_name(name):
    """A Swift-safe identifier: "Quiet Timer" -> QuietTimer."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    joined = "".join(word[:1].upper() + word[1:] for word in words)
    if not joined:
        raise ShipkitError("The name needs at least one letter from A to Z, for the code. Pass --module.")
    return "App" + joined if joined[0].isdigit() else joined


def new_state(idea, name, platform, bundle_id, price, audience, eea, features, module=None):
    module = module or module_name(name)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", module):
        raise ShipkitError("The module name must be letters and digits only: %s" % module)
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", bundle_id):
        raise ShipkitError("A bundle ID looks like com.yourname.app, not %s" % bundle_id)
    unknown = sorted(set(features) - set(FEATURES))
    if unknown:
        raise ShipkitError("Unknown features: %s. Known: %s" % (", ".join(unknown), ", ".join(FEATURES)))
    if price == "iap":
        features = sorted(set(features) | {"purchases"})
    return {
        "schema": 1,
        "idea": idea,
        "app": {"name": name, "module": module, "bundleId": bundle_id, "platform": platform},
        "price": price,
        "audience": audience,
        "eea": eea,
        "features": sorted(set(features)),
        "hosts": [],
        "gates": {gate: {"state": "open"} for gate in GATES},
        "needs": {},
    }


# ---------------------------------------------------------------- asking first

# Some actions belong to the person. The pre-bash hook makes Claude Code ask, and leaves a slip naming the exact action. When
# Claude runs this script, the action goes ahead only with that slip, so a command the hook failed to recognise (a
# variable, a loop) is refused instead of slipping through. In your own Terminal no slip is needed.
SLIP_LIFE = 3600


def slip(root, action):
    name = hashlib.sha256(("%s\n%s" % (root, action)).encode()).hexdigest()
    return pathlib.Path(tempfile.gettempdir()) / ("shipkit-%d" % os.getuid()) / name


def leave_slip(root, action):
    path = slip(root, action)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.touch()


def must_be_asked(root, action, script="shipkit.py"):
    if not os.environ.get("CLAUDECODE"):
        return
    path = slip(root, action)
    try:
        fresh = time.time() - path.stat().st_mtime < SLIP_LIFE
        path.unlink()
    except OSError:
        fresh = False
    if not fresh:
        raise ShipkitError("The person has to be asked about '%s' first. Run it as one plain command with the full path, "
                           "%s %s, without variables or loops." % (action, script, action))


# ---------------------------------------------------------------- needs

def tags(state):
    found = {"always", "platform:" + state["app"]["platform"], "price:" + state["price"],
             "audience:" + state["audience"]}
    found.update("feature:" + feature for feature in state["features"])
    if state.get("eea"):
        found.add("regions:eea")
    if state.get("hosts"):
        found.add("hosts")
    return found


def catalogue():
    return json.loads((ROOT / "catalog" / "needs.json").read_text(encoding="utf-8"))["needs"]


def needs_for(state):
    """Every need this app has, each with its recorded status."""
    have = tags(state)
    result = []
    for need in catalogue():
        if any(all(part in have for part in option.split("+")) for option in need["when"]):
            record = state["needs"].get(need["id"], {})
            result.append(dict(need, status=record.get("status", "open"), note=record.get("note", "")))
    return result


def open_needs(state, stage):
    """Needs still open that must be settled by `stage` or an earlier one."""
    due = STAGES[: STAGES.index(stage) + 1]
    return [need for need in needs_for(state) if need["by"] in due and need["status"] == "open"]


def gate_open(state, gate):
    return state["gates"].get(gate, {}).get("state", "open") == "open"


def open_gates(state):
    return [gate for gate in GATES if gate_open(state, gate)]


def mark(state, need_id, status, note):
    if need_id not in {need["id"] for need in catalogue()}:
        raise ShipkitError("There is no need called %s." % need_id)
    state["needs"][need_id] = {"status": status, "note": note, "at": today()}


# ---------------------------------------------------------------- checks

def run(command, timeout=20, quiet=False):
    """(succeeded, output). Never raises for a missing tool or a timeout. quiet drops warnings, for output to be parsed."""
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, timeout=timeout,
                              stderr=subprocess.DEVNULL if quiet else subprocess.STDOUT)
        return done.returncode == 0, done.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def minimum_ios_sdk(day=None):
    """claims.md: apple-sdk-now and apple-sdk-next."""
    return 27 if (day or datetime.date.today()) >= datetime.date(2027, 4, 1) else 26


def check_xcode(root, state):
    ok, out = run(["xcodebuild", "-version"])
    if not ok:
        return False, "xcodebuild does not run: " + (out.splitlines() or ["not found"])[0]
    version = out.splitlines()[0]
    if state["app"]["platform"] == "ios":
        ok, sdk = run(["xcrun", "--sdk", "iphoneos", "--show-sdk-version"], quiet=True)
        if not ok:
            return False, version + " has no iPhone SDK"
        if int(sdk.split(".")[0]) < minimum_ios_sdk():
            return False, "%s has the iOS %s SDK; Apple needs %d or later" % (version, sdk, minimum_ios_sdk())
        return True, "%s, iOS %s SDK" % (version, sdk)
    return True, version


def check_ios_simulator(root, state):
    ok, out = run(["xcrun", "simctl", "list", "devices", "available", "-j"], quiet=True)
    try:
        names = [device["name"] for group in json.loads(out)["devices"].values() for device in group]
    except (ValueError, KeyError):
        return False, "could not list simulators"
    phones = [name for name in names if "iPhone" in name]
    return bool(phones), phones[0] if phones else "no iPhone simulator installed"


def check_xcodegen(root, state):
    ok, out = run(["xcodegen", "--version"])
    return ok, out if ok else "not installed"


def check_github(root, state):
    ok, _ = run(["gh", "auth", "status"])
    return ok, "signed in" if ok else "gh is missing or not signed in"


def key_path(details):
    if not details.get("keyId"):
        return None
    path = pathlib.Path.home() / ".appstoreconnect" / "private_keys" / ("AuthKey_%s.p8" % details["keyId"])
    return path if path.is_file() else None


def check_api_key(root, state):
    details = account()
    missing = [label for label, key in (("team ID", "teamId"), ("key ID", "keyId"), ("issuer ID", "issuerId"))
               if not details.get(key)]
    if missing:
        return False, "missing: " + ", ".join(missing)
    if not key_path(details):
        return False, "AuthKey_%s.p8 is not in ~/.appstoreconnect/private_keys" % details["keyId"]
    if details.get("verifiedKeyId") != details["keyId"]:
        return False, "saved but not tested with Apple yet: run asc.py verify"
    return True, "tested with Apple"


def identities(pattern, codesigning):
    command = ["security", "find-identity", "-v"] + (["-p", "codesigning"] if codesigning else [])
    team = account().get("teamId")
    names = re.findall(r'"([^"]+)"', run(command)[1])
    return [name for name in names if re.match(pattern, name) and (not team or "(%s)" % team in name)]


def check_distribution_certificate(root, state):
    found = identities(r"Apple Distribution", True)
    return bool(found), "found" if found else "none for your team in the keychain"


def check_installer_certificate(root, state):
    found = identities(r"(3rd Party Mac Developer Installer|Mac Installer Distribution)", False)
    return bool(found), "found" if found else "none for your team in the keychain"


def profile_path(state):
    return config_dir() / "profiles" / (state["app"]["bundleId"] + ".profile")


def check_profile(root, state):
    path = profile_path(state)
    if not path.is_file():
        return False, "not downloaded"
    ok, out = run(["security", "cms", "-D", "-i", str(path)], quiet=True)
    match = re.search(r"<key>ExpirationDate</key>\s*<date>(\d{4}-\d{2}-\d{2})", out)
    if not ok or not match:
        return False, "the saved profile cannot be read"
    return match.group(1) > today(), "expires " + match.group(1)


def check_github_repo(root, state):
    ok, out = run(["git", "-C", str(root), "remote", "get-url", "origin"])
    return ok, out if ok else "no remote yet"


SECRET_NAMES = ("APPLE_CERT_P12", "APPLE_CERT_PASSWORD", "APPLE_PROFILE", "ASC_KEY_P8", "ASC_KEY_ID", "ASC_ISSUER_ID")


def check_release_secrets(root, state):
    if not check_github_repo(root, state)[0]:
        return False, "needs the GitHub repository first"
    try:
        done = subprocess.run(["gh", "secret", "list", "--json", "name", "-q", ".[].name"], cwd=str(root),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False, "could not ask GitHub"
    have = set(done.stdout.decode().split())
    missing = [name for name in SECRET_NAMES if name not in have]
    return not missing, "all stored" if not missing else "missing: " + ", ".join(missing)


def check_sandbox(root, state):
    path = pathlib.Path(root) / "App" / "project.yml"
    if not path.is_file():
        return False, "no App/project.yml yet"
    ok = re.search(r"com\.apple\.security\.app-sandbox:\s*true", path.read_text(encoding="utf-8"))
    return bool(ok), "on" if ok else "not set in App/project.yml"


def check_privacy_manifest(root, state):
    found = glob.glob(str(pathlib.Path(root) / "App" / "*" / "PrivacyInfo.xcprivacy"))
    if not found:
        return False, "no PrivacyInfo.xcprivacy"
    try:
        plistlib.loads(pathlib.Path(found[0]).read_bytes())
    except Exception:  # plistlib raises several unrelated types for a broken file
        return False, "PrivacyInfo.xcprivacy is not a valid property list"
    return True, "present"


def check_icon(root, state):
    pattern = pathlib.Path(root) / "App" / "*" / "Assets.xcassets" / "AppIcon.appiconset" / "*.png"
    images = glob.glob(str(pattern))
    return bool(images), "%d image(s)" % len(images) if images else "no artwork in AppIcon"


def check_review_notes(root, state):
    path = pathlib.Path(root) / "docs" / "review-notes.md"
    if not path.is_file():
        return False, "no docs/review-notes.md"
    blanks = len(re.findall(r"\[TODO", path.read_text(encoding="utf-8")))
    return blanks == 0, "complete" if not blanks else "%d blanks to fill in" % blanks


def check_wrangler(root, state):
    ok, out = run(["wrangler", "whoami"])
    ok = ok and "not authenticated" not in out.lower()
    return ok, "signed in" if ok else "wrangler is missing or not signed in"


def run_checks(root, state):
    """Refresh every need that has an automatic check. A deliberate deferral is kept unless the check now passes."""
    results = {}
    for need in needs_for(state):
        name = need.get("check")
        if not name:
            continue
        ok, detail = globals()["check_" + name](root, state)
        results[need["id"]] = (ok, detail)
        if ok:
            mark(state, need["id"], "done", detail)
        elif need["status"] != "deferred":
            mark(state, need["id"], "open", detail)
    return results


# ---------------------------------------------------------------- facts

def stale_claims(day=None, horizon=90):
    day = day or datetime.date.today()
    old = []
    for line in (ROOT / "catalog" / "claims.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"\| `([\w-]+)` \|.*\| (\d{4}-\d{2}-\d{2}) \|", line)
        if match and (day - datetime.date.fromisoformat(match.group(2))).days > horizon:
            old.append(match.group(1))
    return old


# ---------------------------------------------------------------- templates

def placeholders(state):
    app = state["app"]
    return {
        "__APP_NAME__": app["name"],
        "__MODULE__": app["module"],
        "__BUNDLE_ID__": app["bundleId"],
        "__BUNDLE_PREFIX__": app["bundleId"].rsplit(".", 1)[0],
        "__TEAM_ID__": account().get("teamId", ""),
        "__PLATFORM__": app["platform"],
        "__IDEA__": state["idea"],
    }


def render(source, target, state):
    """Copy a template folder, filling placeholders in paths and text. Never overwrites a file.

    dot-name becomes .name, and name.ios / name.macos is copied only for that platform.
    """
    values = placeholders(state)
    platform = state["app"]["platform"]
    written, kept = [], []
    for path in sorted(pathlib.Path(source).rglob("*")):
        if path.is_dir() or path.name == ".DS_Store":
            continue
        parts = [("." + part[4:]) if part.startswith("dot-") else part for part in path.relative_to(source).parts]
        suffix = parts[-1].rsplit(".", 1)[-1]
        if suffix in PLATFORMS:
            if suffix != platform:
                continue
            parts[-1] = parts[-1].rsplit(".", 1)[0]
        relative = "/".join(parts)
        for key, value in values.items():
            relative = relative.replace(key, value)
        destination = pathlib.Path(target) / relative
        if destination.exists():
            kept.append(relative)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            destination.write_bytes(data)
        else:
            for key, value in values.items():
                text = text.replace(key, value)
            destination.write_text(text, encoding="utf-8")
        destination.chmod(path.stat().st_mode & 0o777)
        written.append(relative)
    return written, kept


# ---------------------------------------------------------------- output

MARKS = {"done": "[x]", "open": "[ ]", "deferred": "[-]"}


def describe(state):
    app = state["app"]
    lines = ["%s (%s, %s) %s" % (app["name"], {"ios": "iPhone/iPad", "macos": "Mac"}[app["platform"]],
                                 app["bundleId"], state["idea"])]
    gates = []
    for gate in GATES:
        record = state["gates"].get(gate, {})
        gates.append("%s: %s" % (gate, record.get("state", "open")))
    lines.append("Gates    " + "   ".join(gates))
    waiting = [need for need in needs_for(state) if need["status"] == "open" and need["who"] == "you"]
    if waiting:
        lines.append("Waiting on you:")
        for need in sorted(waiting, key=lambda n: (STAGES.index(n["by"]), not n.get("slow"))):
            lines.append("  - %s (before %s%s)" % (need["title"], need["by"], ", can take days" if need.get("slow") else ""))
    return lines


def print_needs(state, stage=None, steps=False):
    needs = [need for need in needs_for(state) if not stage or need["by"] == stage]
    for group in STAGES:
        rows = [need for need in needs if need["by"] == group]
        if not rows:
            continue
        print("\nBefore %s" % group)
        for need in sorted(rows, key=lambda n: (n["status"] != "open", n["who"] != "you", not n.get("slow"))):
            extra = " (%s)" % need["note"] if need["note"] else ""
            slow = " SLOW: start now." if need.get("slow") and need["status"] == "open" else ""
            print("  %s %-26s %-8s %s%s%s" % (MARKS[need["status"]], need["id"], need["who"], need["title"], extra, slow))
            if steps and need["status"] == "open":
                for number, step in enumerate(need["steps"], 1):
                    print("        %d. %s" % (number, step))
                if need.get("url"):
                    print("        " + need["url"])


# ---------------------------------------------------------------- commands

def require():
    root = find_root()
    if not root:
        raise ShipkitError("No shipkit.json here. Start with /shipkit:start.")
    return root, load(root)


def cmd_init(args):
    target = pathlib.Path(args.dir).resolve()
    if (target / STATE).exists():
        raise ShipkitError("shipkit.json already exists in %s" % target)
    state = new_state(args.idea, args.name, args.platform, args.bundle_id, args.price, args.audience,
                      args.eea == "yes", args.feature or [], args.module)
    target.mkdir(parents=True, exist_ok=True)
    save(target, state)
    print("Created %s" % (target / STATE))
    print_needs(state)


def cmd_status(args):
    root, state = require()
    print("\n".join(describe(state)))


def cmd_needs(args):
    root, state = require()
    if args.json:
        print(json.dumps(needs_for(state), indent=2))
    else:
        print_needs(state, args.stage, args.steps)


def cmd_check(args):
    root, state = require()
    results = run_checks(root, state)
    save(root, state)
    for need_id, (ok, detail) in results.items():
        print("%s %-26s %s" % ("ok  " if ok else "MISS", need_id, detail))


def cmd_done(args):
    root, state = require()
    mark(state, args.need, "done", args.note)
    save(root, state)
    print("Recorded %s." % args.need)


def cmd_defer(args):
    root, state = require()
    must_be_asked(root, "defer " + args.need)
    mark(state, args.need, "deferred", args.reason)
    save(root, state)
    print("Deferred %s: %s" % (args.need, args.reason))


def cmd_gate(args):
    root, state = require()
    if args.action == "pass" and args.gate == "setup":
        left = open_needs(state, "build")
        if left:
            raise ShipkitError("Setup is not finished. Still open: %s" % ", ".join(need["id"] for need in left))
    if args.action == "defer" and not args.note:
        raise ShipkitError("Say why with --note, so the reason is not lost.")
    if args.action != "reopen":
        must_be_asked(root, "gate %s %s" % (args.action, args.gate))
    word = {"pass": "passed", "defer": "deferred", "reopen": "open"}[args.action]
    state["gates"][args.gate] = {"state": word, "note": args.note, "at": today()}
    save(root, state)
    print("%s: %s" % (args.gate, word))


def cmd_feature(args):
    root, state = require()
    if args.name not in FEATURES:
        raise ShipkitError("Known features: " + ", ".join(FEATURES))
    before = {need["id"] for need in needs_for(state)}
    features = set(state["features"])
    (features.add if args.action == "add" else features.discard)(args.name)
    state["features"] = sorted(features)
    save(root, state)
    new = [need for need in needs_for(state) if need["id"] not in before]
    print("Features: " + (", ".join(state["features"]) or "none"))
    for need in new:
        print("  now also needs: %s (before %s)" % (need["title"], need["by"]))


def cmd_set(args):
    root, state = require()
    allowed = {"price": PRICES, "audience": AUDIENCES, "eea": ("yes", "no")}[args.field]
    if args.value not in allowed:
        raise ShipkitError("%s must be one of: %s" % (args.field, ", ".join(allowed)))
    state[args.field] = args.value == "yes" if args.field == "eea" else args.value
    save(root, state)
    print("%s is now %s." % (args.field, args.value))


def cmd_account(args):
    details = account()
    for key, value in (("teamId", args.team), ("keyId", args.key), ("issuerId", args.issuer)):
        if value:
            details[key] = value.strip()
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "account.json"
    path.write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    print("Saved to %s. The key file itself was not read." % path)


def cmd_ready(args):
    root, state = require()
    run_checks(root, state)
    save(root, state)
    left = open_needs(state, args.stage)
    blocked = open_gates(state)
    if left or blocked:
        for gate in blocked:
            print("Gate open: " + gate)
        for need in left:
            print("Missing: %s (%s)" % (need["title"], need["id"]))
        sys.exit(1)
    print("Ready to %s." % args.stage)


def cmd_scaffold(args):
    root, state = require()
    blocked = open_gates(state)
    if blocked:
        raise ShipkitError("These gates are still open: %s" % ", ".join(blocked))
    written, kept = render(ROOT / "templates" / "app", root, state)
    print("Wrote %d files%s." % (len(written), "; kept your own: " + ", ".join(kept) if kept else ""))
    if shutil.which("xcodegen"):
        done = subprocess.run(["xcodegen", "--quiet"], cwd=str(root / "App"))
        if done.returncode:
            raise ShipkitError("xcodegen failed; see its message above.")
        print("Generated App/%s.xcodeproj." % state["app"]["module"])


def cmd_site(args):
    root, state = require()
    written, kept = render(ROOT / "templates" / "site", pathlib.Path(args.dir), state)
    print("Wrote %d pages to %s%s." % (len(written), args.dir, "; kept: " + ", ".join(kept) if kept else ""))
    told = [FEATURES[name] for name in state["features"]] + ["contacts " + host for host in state["hosts"]]
    if told:
        print("The privacy policy must cover: " + "; ".join(told))


def cmd_facts(args):
    old = stale_claims()
    print("Stale, check again before relying on them: " + ", ".join(old) if old else "Every fact is under 90 days old.")


def parser():
    top = argparse.ArgumentParser(prog="shipkit.py", description=__doc__.splitlines()[0])
    commands = top.add_subparsers(dest="command", required=True)

    def add(name, function, text):
        sub = commands.add_parser(name, help=text)
        sub.set_defaults(function=function)
        return sub

    sub = add("init", cmd_init, "create shipkit.json")
    sub.add_argument("--dir", default=".")
    sub.add_argument("--idea", required=True)
    sub.add_argument("--name", required=True)
    sub.add_argument("--module")
    sub.add_argument("--platform", choices=PLATFORMS, required=True)
    sub.add_argument("--bundle-id", required=True)
    sub.add_argument("--price", choices=PRICES, required=True)
    sub.add_argument("--audience", choices=AUDIENCES, required=True)
    sub.add_argument("--eea", choices=("yes", "no"), required=True, help="offered in the EU/EEA, UK or Switzerland")
    sub.add_argument("--feature", action="append", choices=sorted(FEATURES))

    add("status", cmd_status, "where this app stands")
    sub = add("needs", cmd_needs, "everything this app needs")
    sub.add_argument("--stage", choices=STAGES)
    sub.add_argument("--steps", action="store_true", help="show how to do each open one")
    sub.add_argument("--json", action="store_true")
    add("check", cmd_check, "run every automatic check")
    sub = add("done", cmd_done, "record that a person finished something")
    sub.add_argument("need")
    sub.add_argument("--note", default="")
    sub = add("defer", cmd_defer, "put something off on purpose")
    sub.add_argument("need")
    sub.add_argument("--reason", required=True)
    sub = add("gate", cmd_gate, "pass, defer or reopen a gate")
    sub.add_argument("action", choices=("pass", "defer", "reopen"))
    sub.add_argument("gate", choices=GATES)
    sub.add_argument("--note", default="")
    sub = add("feature", cmd_feature, "add or remove a feature")
    sub.add_argument("action", choices=("add", "remove"))
    sub.add_argument("name")
    sub = add("set", cmd_set, "change the price, audience or regions")
    sub.add_argument("field", choices=("price", "audience", "eea"))
    sub.add_argument("value")
    sub = add("account", cmd_account, "save the IDs shared by all your apps")
    sub.add_argument("--team")
    sub.add_argument("--key")
    sub.add_argument("--issuer")
    sub = add("ready", cmd_ready, "exit 0 only if nothing is missing for a stage")
    sub.add_argument("stage", choices=STAGES)
    add("scaffold", cmd_scaffold, "write the app template")
    sub = add("site", cmd_site, "write the privacy and support pages")
    sub.add_argument("dir")
    add("facts", cmd_facts, "list facts that need checking again")
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.function(args)
    except ShipkitError as error:
        print("shipkit: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

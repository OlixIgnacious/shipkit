#!/usr/bin/env python3
"""shipkit's Claude Code hooks. Usage: hooks.py session-start | pre-write | pre-bash | post-write (event JSON on stdin).

The plugin is installed for every project, so each hook first looks for shipkit.json and does nothing without one.
These are guard rails against mistakes, not a security boundary: a determined command can get around a pattern.
"""
import json
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import shipkit  # noqa: E402

SECRETS = (
    ("a private key", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[0-9A-Za-z_-]{20,}")),
    ("an OpenAI key", re.compile(r"\bsk-(?:proj-)?[0-9A-Za-z]{32,}")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{50,})")),
    ("a Supabase secret key", re.compile(r"\bsb_secret_[0-9A-Za-z_-]{20,}")),
    ("an AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)
KEY_FILE = re.compile(r"\.(?:p8|p12|mobileprovision|provisionprofile)\b|(?:^|[\s/'\"=])\.env(?:\.(?!example\b|sample\b)\w+)?(?=$|[\s'\";|&)])")
READERS = r"cat|less|more|head|tail|strings|xxd|hexdump|od|base64|grep|rg|sed|awk|bat|nl|pbcopy|open|code|vim|nano"
READS_KEY = re.compile(r"(?:^|[|;&(]\s*|\s)(?:%s)\s[^|;&]*" % READERS)
SWIFT_REDIRECT = re.compile(r"(?:>>?|\btee\b(?:\s+-a)?|\bsed\s+-i\b[^|;&]*?)\s*['\"]?[^\s'\"|;&]*\.swift\b")
OUTWARD = (
    (re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?tag\s+(?!-l\b|--list\b|-d\b|--delete\b|--points-at\b|--contains\b)[^\s|;&]"),
     "This creates a version tag. Pushing it starts a TestFlight build."),
    # A variable could hold a tag, so a push with one is asked about too.
    (re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?push\b[^|;&]*(?:--tags|--follow-tags|\s['\"]?v\d|refs/tags/|\$)"),
     "This may push a version tag, which builds the app and uploads it to TestFlight."),
    (re.compile(r"\baltool\b[^|;&]*--upload"), "This uploads a build to Apple."),
    (re.compile(r"release\.sh\b[\s\S]*--upload"), "This builds the app and uploads it to TestFlight."),
    (re.compile(r"\bgh\s+workflow\s+run\b"), "This starts a workflow on GitHub, which may send a build to TestFlight."),
    (re.compile(r"\bgh\s+repo\s+create\b"), "This creates a repository on GitHub."),
    (re.compile(r"\bgh\s+secret\s+set\b|setup-secrets\.sh\b"), "This stores a secret on GitHub."),
    (re.compile(r"\bwrangler\s+(?:deploy|publish)\b"), "This puts server code live on Cloudflare."),
)
# Actions that shipkit.py and asc.py refuse unless this hook has asked (see "asking first" in shipkit.py).
OWNED = re.compile(r"(?:shipkit|asc)\.py['\"]?\s+((?:gate\s+(?:pass|defer)\s+(?:research|setup|mock))|(?:defer\s+[\w-]+)"
                   r"|(?:(?:bundle-id|profile|listing)\b(?!\s+--dry-run)))")
QUESTIONS = {
    "gate pass research": "Go ahead with this idea?",
    "gate pass setup": "Is setup finished for this app?",
    "gate pass mock": "Do you approve the mock-ups?",
    "bundle-id": "Register this app's identifier in your Apple developer account?",
    "profile": "Make a provisioning profile in your Apple developer account?",
    "listing": "Send the listing text and review notes to App Store Connect? Nothing is submitted for review.",
}

# What code reveals about features. Each pattern is specific enough that a match nearly always means the feature is used.
FEATURE_SIGNS = (
    ("icloud", re.compile(r"\bimport CloudKit\b|\bCK(?:Container|SyncEngine)\b|com\.apple\.developer\.icloud|NSUbiquitousKeyValueStore|cloudKitDatabase:\s*\.(?!none)")),
    ("push", re.compile(r"registerForRemoteNotifications|\baps-environment\b")),
    ("accounts", re.compile(r"ASAuthorizationAppleID|SignInWithAppleButton|com\.apple\.developer\.applesignin")),
    ("purchases", re.compile(r"\bimport StoreKit\b(?![\s\S]*\brequestReview\b)|\bProduct\.products\(|\bStoreView\b|\bSubscriptionStoreView\b")),
    ("ai-ondevice", re.compile(r"\bSystemLanguageModel\b")),
    ("ai-pcc", re.compile(r"private-cloud-compute", re.I)),
)
HOST = re.compile(r"[\"'](?:https?|wss?)://([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
QUIET_HOSTS = ("apple.com", "example.com", "w3.org")
AI_HOSTS = ("generativelanguage.googleapis.com", "api.openai.com", "api.anthropic.com")
# Apple's required-reason APIs: a use needs a matching entry in PrivacyInfo.xcprivacy.
REASON_APIS = (
    ("NSPrivacyAccessedAPICategoryUserDefaults", re.compile(r"\bUserDefaults\b|@AppStorage\b")),
    ("NSPrivacyAccessedAPICategoryFileTimestamp", re.compile(r"\.(?:creationDate|modificationDate|contentModificationDate)(?:Key)?\b|\b(?:getattrlist|fstat|lstat)\b")),
    ("NSPrivacyAccessedAPICategorySystemBootTime", re.compile(r"\bsystemUptime\b|\bmach_absolute_time\b")),
    ("NSPrivacyAccessedAPICategoryDiskSpace", re.compile(r"volumeAvailableCapacity|\.system(?:Free)?Size\b|\bstatv?fs\b")),
)


def emit(event, **fields):
    print(json.dumps({"hookSpecificOutput": dict(hookEventName=event, **fields)}))
    sys.exit(0)


def decide(decision, reason):
    emit("PreToolUse", permissionDecision=decision, permissionDecisionReason="shipkit: " + reason)


def secret_in(text):
    for label, pattern in SECRETS:
        if pattern.search(text):
            return label
    return None


def gate_message(gates):
    first = gates[0]
    how = {"research": "/shipkit:research", "setup": "/shipkit:setup", "mock": "/shipkit:mock"}[first]
    return ("app code is locked until these are settled: %s. Next step: %s. The user can also choose to put a gate off."
            % (", ".join(gates), how))


def is_app_code(relative):
    return relative.startswith("App/") or relative.endswith((".swift", ".metal"))


def session_start(event, root, state):
    lines = ["shipkit project."] + shipkit.describe(state)
    old = shipkit.stale_claims()
    if old:
        lines.append("Facts over 90 days old in catalog/claims.md, to be checked before use: " + ", ".join(old))
    lines.append("Commands: /shipkit:start resumes, /shipkit:status shows everything.")
    print("\n".join(lines))


def pre_write(event, root, state):
    tool = event.get("tool_input") or {}
    path = target_path(event)
    if not path:
        return
    relative = relative_to(root, path)
    if relative is None:
        return
    if relative == shipkit.STATE:
        decide("deny", "shipkit.json is changed only through shipkit.py, so that gates cannot be skipped by accident.")
    if ".xcodeproj/" in relative + "/":
        decide("deny", "the Xcode project is generated. Edit App/project.yml instead; it is regenerated for you.")
    new_text = " ".join([str(tool.get(key) or "") for key in ("content", "new_string", "new_source")]
                        + [str(edit.get("new_string", "")) for edit in tool.get("edits") or []])
    found = secret_in(new_text)
    if found:
        decide("deny", "this would write %s into %s. Keep it in the Keychain, a Worker secret or GitHub secrets."
               % (found, relative))
    if is_app_code(relative):
        gates = shipkit.open_gates(state)
        if gates:
            decide("deny", gate_message(gates))


def pre_bash(event, root, state):
    command = str((event.get("tool_input") or {}).get("command") or "")
    for match in READS_KEY.finditer(command):
        if KEY_FILE.search(match.group(0)):
            decide("deny", "that would show the contents of a key or certificate file. Pass its path to a tool instead.")
    if re.search(r"\bgit\b[^|;&]*\badd\b[^|;&]*\.(?:p8|p12|mobileprovision|provisionprofile)\b", command):
        decide("deny", "signing files must never be committed.")
    if re.search(r"\bgit\b[^|;&]*\bcommit\b", command):
        problem = secret_in_changes(root, wide=bool(re.search(r"\badd\b|\s-\w*a|--all", command)))
        if problem:
            decide("deny", problem)
    if SWIFT_REDIRECT.search(command):
        gates = shipkit.open_gates(state)
        if gates:
            decide("deny", gate_message(gates))
    actions = [" ".join(action.split()) for action in OWNED.findall(command)]
    if actions:
        for action in actions:
            shipkit.leave_slip(root, action)
        decide("ask", " ".join(QUESTIONS.get(action, "Put off '%s' on purpose?" % action.split()[-1]) for action in actions))
    for pattern, reason in OUTWARD:
        if pattern.search(command):
            decide("ask", reason)


def secret_in_changes(root, wide):
    def git(*arguments):
        done = subprocess.run(["git", "-C", str(root)] + list(arguments), stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=10)
        return done.stdout.decode("utf-8", "replace")

    names = git("diff", "--cached", "--name-only", "-z", "--diff-filter=d").split("\0")
    text = git("diff", "--cached", "-U0")
    if wide:
        # `git add` in the same command has not run yet, so look at everything it could pick up.
        text += git("diff", "-U0")
        untracked = [name for name in git("ls-files", "--others", "--exclude-standard", "-z").split("\0") if name]
        names += git("diff", "--name-only", "-z", "--diff-filter=d").split("\0") + untracked
        for name in untracked:
            path = pathlib.Path(root) / name
            if path.is_file() and path.stat().st_size < 1000000:
                text += "\n" + path.read_text(encoding="utf-8", errors="replace")
    for name in names:
        if re.search(r"\.(?:p8|p12|mobileprovision|provisionprofile)$|(?:^|/)\.env(?:\.(?!example$|sample$)\w+)?$", name):
            return "%s would be committed. Add it to .gitignore first." % name
    added = "\n".join(line for line in text.splitlines() if not line.startswith("-") or line.startswith("-----"))
    found = secret_in(added)
    return "the changes contain %s. Remove it, and revoke it if it was ever pushed." % found if found else None


def post_write(event, root, state):
    path = target_path(event)
    relative = relative_to(root, path) if path else None
    if relative is None or not os.path.isfile(path):
        return
    notes = []
    if relative == "App/project.yml":
        notes += regenerate(root)
    if relative.endswith((".swift", ".entitlements")) or relative == "App/project.yml":
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
        in_tests = "Tests/" in relative
        if not in_tests:
            notes += drift(root, state, relative, text)
            notes += missing_reasons(root, text)
    if notes:
        emit("PostToolUse", additionalContext="shipkit noticed after this edit:\n- " + "\n- ".join(notes))


def regenerate(root):
    try:
        done = subprocess.run(["xcodegen", "--quiet"], cwd=str(root / "App"), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=45)
    except (OSError, subprocess.TimeoutExpired) as error:
        return ["The Xcode project was not regenerated: %s" % error]
    if done.returncode:
        return ["xcodegen rejected App/project.yml: " + done.stdout.decode("utf-8", "replace").strip()[-600:]]
    return []


def drift(root, state, relative, text):
    """Record features and hosts the code now uses, and report the needs they bring."""
    notes = []
    before = {need["id"] for need in shipkit.needs_for(state)}
    code = re.sub(r"(?m)^\s*(?://|#).*$", "", text)
    features = [name for name, pattern in FEATURE_SIGNS if name not in state["features"] and pattern.search(code)]
    hosts = sorted({host.lower() for host in HOST.findall(code)} - set(state["hosts"]))
    hosts = [host for host in hosts if not any(host == quiet or host.endswith("." + quiet) for quiet in QUIET_HOSTS)]
    for host in hosts:
        if host in AI_HOSTS:
            notes.append("%s calls %s directly. The key would ship inside the app: go through a Worker instead." % (relative, host))
    if features or hosts:
        state["features"] = sorted(set(state["features"]) | set(features))
        state["hosts"] = sorted(set(state["hosts"]) | set(hosts))
        shipkit.save(root, state)
        for feature in features:
            notes.append("%s now uses: %s." % (relative, shipkit.FEATURES[feature]))
        for host in hosts:
            notes.append("New network host: %s. The privacy policy and review notes must mention it." % host)
        for need in shipkit.needs_for(state):
            if need["id"] not in before:
                notes.append("New need before %s: %s (%s). %s" % (
                    need["by"], need["title"], "the user has to do this" if need["who"] == "you" else "shipkit can do this",
                    need["steps"][0]))
    return notes


def missing_reasons(root, text):
    manifests = list((root / "App").glob("*/PrivacyInfo.xcprivacy"))
    if not manifests:
        return []
    declared = manifests[0].read_text(encoding="utf-8", errors="replace")
    return ["This uses an API that Apple wants a reason for. Add %s to %s." % (category, manifests[0].relative_to(root))
            for category, pattern in REASON_APIS if category not in declared and pattern.search(text)]


def target_path(event):
    tool = event.get("tool_input") or {}
    path = tool.get("file_path") or tool.get("notebook_path")
    return os.path.join(event.get("cwd") or os.getcwd(), path) if path else None


def relative_to(root, path):
    try:
        return pathlib.Path(os.path.realpath(path)).relative_to(root).as_posix()
    except ValueError:
        return None


def project_for(name, event):
    """The app folder this event is about: the edited file's own project, else the working folder's."""
    start = event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    path = target_path(event) if name.endswith("write") else None
    if path:
        folder = pathlib.Path(path).parent
        while not folder.exists():
            folder = folder.parent
        start = folder
    return shipkit.find_root(start)


HANDLERS = {"session-start": session_start, "pre-write": pre_write, "pre-bash": pre_bash, "post-write": post_write}


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in HANDLERS:
        return 0
    try:
        event = json.load(sys.stdin)
        root = project_for(name, event)
    except ValueError:
        return 0
    if not root:
        return 0
    try:
        HANDLERS[name](event, root, shipkit.load(root))
    except shipkit.ShipkitError as error:
        print("shipkit: %s" % error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

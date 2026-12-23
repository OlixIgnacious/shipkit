import json
import subprocess
import unittest

from helpers import ProjectCase, ROOT, shipkit

# Built in pieces so that secret scanners do not flag this file.
GOOGLE_KEY = "AI" + "za" + "x" * 35
PEM = "-----BEGIN " + "PRIVATE KEY-----"


class SilentElsewhere(ProjectCase):
    def test_no_output_without_shipkit_json(self):
        self.file("App/A.swift", "import CloudKit")
        self.assertEqual(self.hook("session-start"), "")
        self.assertEqual(self.hook("pre-write", file_path=str(self.root / "App/A.swift"), content=GOOGLE_KEY), "")
        self.assertEqual(self.hook("pre-bash", command="cat key.p8 && git push --tags"), "")
        self.assertEqual(self.hook("post-write", file_path=str(self.root / "App/A.swift")), "")

    def test_files_outside_the_app_are_left_alone(self):
        self.write_state()
        outside = self.root.parent / "other" / "B.swift"
        self.assertEqual(self.hook("pre-write", file_path=str(outside), content="x"), "")


class PreWrite(ProjectCase):
    def write(self, relative, content="x"):
        result = self.hook("pre-write", file_path=str(self.root / relative), content=content)
        return result["permissionDecision"] if result else "none"

    def test_code_is_locked_until_gates_are_settled(self):
        self.write_state()
        self.assertEqual(self.write("App/Timer/View.swift"), "deny")
        self.assertEqual(self.write("App/project.yml"), "deny")
        self.assertEqual(self.write("docs/research.md"), "none")
        self.write_state(gates="passed")
        self.assertEqual(self.write("App/Timer/View.swift"), "none")
        self.write_state(gates="deferred")
        self.assertEqual(self.write("App/Timer/View.swift"), "none")

    def test_generated_and_state_files_are_protected(self):
        self.write_state(gates="passed")
        self.assertEqual(self.write("App/Timer.xcodeproj/project.pbxproj"), "deny")
        self.assertEqual(self.write("shipkit.json"), "deny")

    def test_secrets_are_refused_anywhere(self):
        self.write_state(gates="passed")
        self.assertEqual(self.write("App/Timer/Key.swift", 'let key = "%s"' % GOOGLE_KEY), "deny")
        self.assertEqual(self.write("notes.md", PEM), "deny")
        result = self.hook("pre-write", file_path=str(self.root / "a.txt"), old_string="a", new_string=GOOGLE_KEY)
        self.assertEqual(result["permissionDecision"], "deny")


class PreBash(ProjectCase):
    def bash(self, command):
        result = self.hook("pre-bash", command=command)
        return result["permissionDecision"] if result else "none"

    def test_decisions(self):
        self.write_state(gates="passed")
        expected = {
            "none": ["swift test", "git status", "git push origin main", "git tag -l", "git tag --list 'v*'", "cat README.md",
                     "cat .env.example", "security import cert.p12 -k build.keychain", "ls ~/.appstoreconnect/private_keys",
                     "scripts/release.sh --check", "python3 asc.py verify", "python3 asc.py profile --dry-run",
                     "python3 shipkit.py needs --steps", "cat App/View.swift > /tmp/copy.txt", "echo hi > App/A.swift"],
            "deny": ["cat ~/keys/AuthKey_ABC.p8", "base64 -i cert.p12", "cd x && head -3 .env", "grep KEY .env.local",
                     "git add AuthKey_ABC.p8"],
            "ask": ["git tag v1.0.0", "git tag -a v1.0.0 -m x", "git push origin v1.0.0", "git push --tags",
                    "git push --follow-tags", "xcrun altool --upload-app -f a.ipa", "scripts/release.sh --upload",
                    "gh workflow run testflight.yml", 'python3 "/p/asc.py" profile', "python3 asc.py listing",
                    "gh repo create x --public", "wrangler deploy", "scripts/setup-secrets.sh",
                    'python3 "/p/scripts/shipkit.py" gate pass research', "python3 shipkit.py gate defer mock --note x",
                    "python3 shipkit.py defer icon --reason later", 'git push origin "$TAG"', "git push origin 'v1.0.0'",
                    "for f in release.sh; do scripts/$f --upload; done"],
        }
        for decision, commands in expected.items():
            for command in commands:
                with self.subTest(command=command):
                    self.assertEqual(self.bash(command), decision)

    def test_gates_open_only_after_the_person_was_asked(self):
        self.write_state()
        self.environment["CLAUDECODE"] = "1"
        script = ROOT / "scripts" / "shipkit.py"
        # A live session got past the first version of the hook with exactly this.
        disguised = 'S="%s"; for g in research mock; do python3 "$S" gate defer $g --note x; done' % script
        self.bash(disguised)
        subprocess.run(["bash", "-c", disguised], cwd=str(self.root), env=self.environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertEqual(shipkit.open_gates(shipkit.load(self.root)), list(shipkit.GATES))
        self.assertIn("has to be asked", self.cli("gate", "pass", "research", code=1))

        self.assertEqual(self.bash('python3 "%s" gate pass research' % script), "ask")
        self.cli("gate", "pass", "mock", code=1)
        self.cli("gate", "pass", "research")
        self.cli("gate", "pass", "research", code=1)
        self.cli("gate", "reopen", "research")
        self.assertIn("has to be asked", self.cli("defer", "icon", "--reason", "x", code=1))

    def test_shell_cannot_write_code_past_the_gates(self):
        self.write_state()
        for command in ("cat > App/A.swift <<'X'\nX", "echo x | tee App/A.swift", "sed -i '' s/a/b/ App/A.swift"):
            with self.subTest(command=command):
                self.assertEqual(self.bash(command), "deny")

    def test_commits_with_secrets_are_stopped(self):
        self.write_state(gates="passed")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.file("ok.txt", "fine")
        self.assertEqual(self.bash("git add . && git commit -m first"), "none")
        self.file("config.txt", GOOGLE_KEY)
        self.assertEqual(self.bash("git commit -m staged-only"), "none")
        self.assertEqual(self.bash("git add . && git commit -m x"), "deny")
        subprocess.run(["git", "-C", str(self.root), "add", "config.txt"], check=True)
        self.assertEqual(self.bash("git commit -m x"), "deny")
        subprocess.run(["git", "-C", str(self.root), "rm", "-q", "-f", "--cached", "config.txt"], check=True)
        (self.root / "config.txt").unlink()
        self.file(".env", "A=1")
        self.assertEqual(self.bash("git add -A && git commit -m x"), "deny")


class PostWrite(ProjectCase):
    def edit(self, relative, text):
        path = self.file(relative, text)
        result = self.hook("post-write", file_path=str(path))
        return result["additionalContext"] if result else ""

    def test_new_capability_adds_its_needs_once(self):
        self.write_state(gates="passed")
        said = self.edit("App/Timer/Sync.swift", "import CloudKit\nlet c = CKContainer.default()")
        self.assertIn("icloud-container", " ".join(n["id"] for n in shipkit.needs_for(shipkit.load(self.root))))
        self.assertIn("iCloud container", said)
        self.assertIn("CloudKit schema", said)
        self.assertEqual(self.edit("App/Timer/Sync.swift", "import CloudKit\n"), "")

    def test_ordinary_code_comments_and_tests_say_nothing(self):
        self.write_state(gates="passed")
        self.assertEqual(self.edit("App/Timer/A.swift", "import SwiftUI\n// import CloudKit\nstruct A {}"), "")
        self.assertEqual(self.edit("App/TimerTests/A.swift", "import CloudKit"), "")
        self.assertEqual(self.edit("App/Timer/B.swift", 'let u = "https://support.apple.com/x"'), "")
        self.assertEqual(self.edit("App/Timer/C.swift", "import StoreKit\n@Environment(\\.requestReview) var r"), "")

    def test_new_hosts_and_direct_ai_calls(self):
        self.write_state(gates="passed")
        self.assertIn("api.weather.dev", self.edit("App/Timer/N.swift", 'URL(string: "https://api.weather.dev/v1")'))
        self.assertEqual(shipkit.load(self.root)["hosts"], ["api.weather.dev"])
        self.assertIn("go through a Worker",
                      self.edit("App/Timer/G.swift", 'URL(string: "https://generativelanguage.googleapis.com/v1")'))

    def test_required_reason_api(self):
        self.write_state(gates="passed")
        self.file("App/Timer/PrivacyInfo.xcprivacy", "NSPrivacyAccessedAPICategoryUserDefaults")
        self.assertEqual(self.edit("App/Timer/A.swift", "UserDefaults.standard"), "")
        self.assertIn("SystemBootTime", self.edit("App/Timer/B.swift", "ProcessInfo.processInfo.systemUptime"))

    def test_bad_project_file_is_reported(self):
        self.write_state(gates="passed")
        self.assertIn("xcodegen", self.edit("App/project.yml", "targets: [not, a, spec"))


class SessionStart(ProjectCase):
    def test_says_what_waits_on_the_person(self):
        self.write_state(price="paid")
        said = self.hook("session-start")
        self.assertIn("research: open", said)
        self.assertIn("Paid Apps Agreement", said)
        self.assertIn("can take days", said)


class Wiring(unittest.TestCase):
    def test_hooks_json_points_at_real_handlers(self):
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
        text = json.dumps(config)
        for name in ("session-start", "pre-write", "pre-bash", "post-write"):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()

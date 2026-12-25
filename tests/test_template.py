import json
import pathlib
import plistlib
import re
import subprocess
import unittest

from helpers import ProjectCase, ROOT, make_state, shipkit


class Rendering(ProjectCase):
    def render(self, platform):
        target = self.root / platform
        state = make_state(platform=platform)
        written, _ = shipkit.render(ROOT / "templates" / "app", target, state)
        return target, state, written

    def test_everything_is_filled_in_for_both_platforms(self):
        for platform in shipkit.PLATFORMS:
            target, _, written = self.render(platform)
            for relative in written:
                self.assertNotRegex(relative, r"__[A-Z]|dot-|\.(ios|macos)$")
                self.assertNotRegex((target / relative).read_text(), r"__(APP_NAME|MODULE|BUNDLE|TEAM|PLATFORM|IDEA)")
            for name in ("App/project.yml", ".github/workflows/testflight.yml", ".claude/settings.json", ".gitignore", "CLAUDE.md"):
                self.assertIn(name, written)
            self.assertTrue((target / "scripts/release.sh").stat().st_mode & 0o100)
            json.loads((target / ".claude/settings.json").read_text())
            json.loads((target / "App/QuietTimer/Assets.xcassets/AppIcon.appiconset/Contents.json").read_text())
            plistlib.loads((target / "App/QuietTimer/PrivacyInfo.xcprivacy").read_bytes())

    def test_existing_files_are_never_replaced(self):
        self.file("ios/CLAUDE.md", "mine")
        target, state, written = self.render("ios")
        self.assertNotIn("CLAUDE.md", written)
        self.assertEqual((target / "CLAUDE.md").read_text(), "mine")

    def test_automatic_checks_read_the_template(self):
        target, state, _ = self.render("macos")
        self.assertTrue(shipkit.check_sandbox(target, state)[0])
        self.assertTrue(shipkit.check_privacy_manifest(target, state)[0])
        self.assertFalse(shipkit.check_icon(target, state)[0])
        self.assertFalse(shipkit.check_review_notes(target, state)[0])

    def test_workflow_script_and_setup_agree_on_secrets(self):
        app = ROOT / "templates" / "app"
        used = set(re.findall(r"secrets\.([A-Z]\w+)", (app / "dot-github/workflows/testflight.yml").read_text()))
        stored = set(re.findall(r"gh secret set (\w+)", (app / "scripts/setup-secrets.sh").read_text()))
        self.assertEqual(used, set(shipkit.SECRET_NAMES))
        self.assertEqual(stored, set(shipkit.SECRET_NAMES))

    def test_scaffold_waits_for_the_gates(self):
        self.write_state()
        self.assertIn("still open", self.cli("scaffold", code=1))

    def test_icon_script(self):
        art = self.root / "art.png"
        subprocess.run(["sips", "-s", "format", "png", "-z", "1024", "1024", "/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericDocumentIcon.icns",
                        "--out", str(art)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target, state, _ = self.render("macos")
        subprocess.run([str(target / "scripts/icon.sh"), str(art)], check=True, stdout=subprocess.DEVNULL)
        images = json.loads((target / "App/QuietTimer/Assets.xcassets/AppIcon.appiconset/Contents.json").read_text())["images"]
        self.assertEqual(len(images), 10)
        self.assertTrue(shipkit.check_icon(target, state)[0])
        phone, _, _ = self.render("ios")
        self.assertNotEqual(subprocess.run([str(phone / "scripts/icon.sh"), str(art)], stderr=subprocess.DEVNULL).returncode, 0)

    def test_release_keeps_out_of_the_folder_an_open_xcode_empties(self):
        target, _, _ = self.render("macos")
        script = (target / "scripts/release.sh").read_text()
        start = script.index("folders=(")
        lines = script[start:script.index("\ndone\n", start) + 6]
        profile = self.file("p.profile", "profile")
        for xcode_open, expected in ((True, 1), (False, 2)):
            home, tools = self.root / ("home%d" % expected), self.root / ("bin%d" % expected)
            tools.mkdir()
            (tools / "pgrep").write_text("#!/bin/bash\nexit %d\n" % (0 if xcode_open else 1))
            (tools / "pgrep").chmod(0o755)
            subprocess.run(["/bin/bash", "-euo", "pipefail", "-c", lines], check=True, env={
                "HOME": str(home), "PATH": "%s:/usr/bin:/bin" % tools, "profile": str(profile), "uuid": "U", "extension": "provisionprofile"})
            found = [path.relative_to(home).parts[1] for path in home.rglob("U.provisionprofile")]
            self.assertEqual(len(found), expected)
            self.assertIn("MobileDevice", found)

    def test_site_says_what_the_policy_must_cover(self):
        self.write_state(features=["ai-gemini"])
        self.assertIn("Google Gemini", self.cli("site", "site"))
        self.assertIn("Quiet Timer", (self.root / "site/privacy.html").read_text())


if __name__ == "__main__":
    unittest.main()

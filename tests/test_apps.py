"""Builds and tests a generated iPhone app and Mac app with Xcode. Slow, so tests/run.sh runs it only with --apps."""
import concurrent.futures
import subprocess
import unittest

from helpers import ProjectCase, ROOT, make_state, shipkit


class GeneratedApps(ProjectCase):
    def build(self, platform):
        target = self.root / platform
        shipkit.render(ROOT / "templates" / "app", target, make_state(platform=platform))
        said = []
        for command in (["scripts/test.sh"], ["scripts/release.sh", "--check"]):
            done = subprocess.run(command, cwd=str(target), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=540)
            said.append("$ %s\n%s" % (" ".join(command), done.stdout.decode("utf-8", "replace")))
            if done.returncode:
                return platform, False, "\n".join(said)
        return platform, True, "\n".join(said)

    def test_both_platforms(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            for platform, ok, said in pool.map(self.build, shipkit.PLATFORMS):
                print("== %s\n%s" % (platform, said))
                with self.subTest(platform=platform):
                    self.assertTrue(ok, said)


if __name__ == "__main__":
    unittest.main()

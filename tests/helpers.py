import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import shipkit  # noqa: E402


def make_state(**changes):
    values = dict(idea="A timer", name="Quiet Timer", platform="ios", bundle_id="com.example.QuietTimer", price="free",
                  audience="everyone", eea=True, features=[])
    values.update(changes)
    return shipkit.new_state(**values)


class ProjectCase(unittest.TestCase):
    """A throwaway app folder and account folder for each test."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = pathlib.Path(self.temporary.name).resolve()
        self.root = base / "app"
        self.root.mkdir()
        self.config = base / "config"
        self.environment = dict(os.environ, SHIPKIT_CONFIG=str(self.config))
        self.environment.pop("CLAUDECODE", None)  # behave like the person's own Terminal unless a test says otherwise

    def write_state(self, gates="open", **changes):
        state = make_state(**changes)
        for gate in shipkit.GATES:
            state["gates"][gate]["state"] = gates
        shipkit.save(self.root, state)
        return state

    def file(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def hook(self, name, cwd=None, **tool_input):
        event = {"cwd": str(cwd or self.root), "tool_input": tool_input}
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "hooks.py"), name], input=json.dumps(event).encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.environment)
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        out = done.stdout.decode()
        return json.loads(out)["hookSpecificOutput"] if out.startswith("{") else out

    def cli(self, *arguments, code=0):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "shipkit.py")] + list(arguments), cwd=str(self.root),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.environment)
        self.assertEqual(done.returncode, code, done.stdout.decode())
        return done.stdout.decode()

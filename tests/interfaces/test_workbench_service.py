"""The Workbench installer and its stack initialization, with disposable host commands."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[2]
UNIT_SOURCE = Path("app/interfaces/workbench")
WORKBENCH = "orchestra-workbench.service"
BOOTSTRAP = "orchestra-stack-init.service"


@unittest.skipIf(os.name == "nt", "the Workbench installer runs in WSL")
class WorkbenchService(unittest.TestCase):
    def setUp(self):
        scratch = REPO / "tmp"
        scratch.mkdir(exist_ok=True)
        self.checkout = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        shutil.copy(REPO / "workers.sh", self.checkout)
        (self.checkout / UNIT_SOURCE).mkdir(parents=True)
        for unit in (REPO / UNIT_SOURCE).glob("*.service"):
            shutil.copy(unit, self.checkout / UNIT_SOURCE)
        # A WSL checkout on a Windows drive may mask execute bits.
        self.bin = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.units = self.checkout / "config/systemd/user"
        self.calls = self.checkout / "calls"
        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}",
                        XDG_CONFIG_HOME=str(self.checkout / "config"), CALLS=str(self.calls))
        self.command("uv", '''
printf 'uv %s\n' "$*" >> "$CALLS"
if [ "$1" = run ]; then echo /fixture/environment; fi
''')
        self.command("systemctl", 'printf "systemctl %s\\n" "$*" >> "$CALLS"')
        self.command("loginctl", "echo yes")

    def command(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + script, encoding="utf-8")
        path.chmod(0o700)

    def workbench(self, action):
        return subprocess.run(["bash", "workers.sh", "workbench", action], cwd=self.checkout,
                              env=self.env, text=True, capture_output=True, timeout=10)

    def test_installed_workbench_pulls_in_stack_initialization(self):
        for _ in range(2):
            result = self.workbench("install")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"Wants={BOOTSTRAP}", (self.units / WORKBENCH).read_text(encoding="utf-8"))
            bootstrap = (self.units / BOOTSTRAP).read_text(encoding="utf-8")
            self.assertIn("Type=oneshot", bootstrap)
            self.assertIn(str(self.checkout), bootstrap)
            self.assertIn("/fixture/environment", bootstrap)
        self.assertIn(f"systemctl --user restart {WORKBENCH}", self.calls.read_text(encoding="utf-8"))

        result = self.workbench("uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.units / BOOTSTRAP).exists())
        self.assertFalse((self.units / WORKBENCH).exists())
        self.assertIn(f"systemctl --user stop {BOOTSTRAP}", self.calls.read_text(encoding="utf-8"))

    def test_initialization_waits_for_docker_then_calls_the_stack_owner(self):
        self.command("sleep", "exit 0")
        self.command("docker", '''
if grep -qx docker "$CALLS" 2>/dev/null; then
    echo 'docker ready' >> "$CALLS"
    exit 0
fi
echo docker >> "$CALLS"
exit 1
''')
        self.command("uv", 'echo "uv $*" >> "$CALLS"; exit 7')
        result = self.workbench("bootstrap")
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.calls.read_text(encoding="utf-8").splitlines(), [
            "docker", "docker ready",
            f"uv --project {self.checkout} run --locked --no-sync python -m app.interfaces.cli --stack start",
        ])

    def test_a_docker_readiness_timeout_fails_without_starting_the_stack(self):
        self.command("timeout", "exit 124")
        result = self.workbench("bootstrap")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Docker", result.stderr)
        self.assertFalse(self.calls.exists())

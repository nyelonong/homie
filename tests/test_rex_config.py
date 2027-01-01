import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(shutil.which("rex"), "rex is not installed")
class RexConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.rex = self.home / ".config/rex"
        shutil.copytree(REPO_ROOT / "config/rex", self.rex)
        (self.rex / "init.lua").write_text('require("homie")\n')

    def diagnostics(self) -> list[dict[str, str]]:
        environment = {name: value for name, value in os.environ.items() if not name.startswith("REX_")}
        result = subprocess.run(
            ["rex", "--autostart=false", "config", "check", "--json", str(self.rex / "init.lua")],
            env={**environment, "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertTrue(result.stdout, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["exists"])
        return report.get("diagnostics", [])

    def append(self, name: str, line: str) -> None:
        with (self.rex / name).open("a") as file:
            file.write(f"{line}\n")

    def test_rex_accepts_every_file(self) -> None:
        self.assertEqual(self.diagnostics(), [])

    def test_a_broken_copy_is_reported(self) -> None:
        for severity, line in (("warning", 'rex.set("no.such.setting", 1)'), ("error", "x = = 1")):
            with self.subTest(severity=severity):
                self.append("vpn.lua", line)
                self.assertIn(severity, [problem["severity"] for problem in self.diagnostics()])


if __name__ == "__main__":
    unittest.main()

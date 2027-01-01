from pathlib import Path
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import doctor  # noqa: E402


HEALTHY_OUTPUT = {
    ("launchctl", "list", doctor.SKHD_LABEL): '{\n\t"Label" = "x";\n\t"PID" = 98225;\n};\n',
    ("ioreg", "-l", "-w0"): '"IOConsoleLocked" = No\n',
    ("hidutil", "property", "--get", "UserKeyMapping"): (
        "(\n        {\n        HIDKeyboardModifierMappingDst = 30064771300;\n"
        "        HIDKeyboardModifierMappingSrc = 30064771129;\n    }\n)\n"
    ),
}


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        root = Path(self._directory.name)
        self.home, self.repo = root / "home", root / "repo"
        (self.repo / "config/rex").mkdir(parents=True)
        (self.repo / "config/rex/homie.lua").write_text("-- rex\n")
        for target, source in doctor.live_files(self.repo):
            repo_file = self.repo / source
            repo_file.parent.mkdir(parents=True, exist_ok=True)
            if not repo_file.exists():
                repo_file.write_text(f"{source}\n")
            live = self.home / target
            live.parent.mkdir(parents=True, exist_ok=True)
            live.symlink_to(repo_file)

    def diagnose(self, **overrides: str) -> dict[str, str]:
        output = {**HEALTHY_OUTPUT, **{tuple(key.split("|")): value for key, value in overrides.items()}}
        results = doctor.check_stack(self.home, self.repo, runner=lambda *command: output.get(command, ""))
        return {name: status for status, name, _ in results}

    def test_healthy_stack_reports_no_problems(self) -> None:
        self.assertEqual(set(self.diagnose().values()), {"ok"})

    def test_stuck_secure_input_fails_and_names_the_holder(self) -> None:
        stuck = '"kCGSSessionSecureInputPID"=171\n'
        self.assertEqual(self.diagnose(**{"ioreg|-l|-w0": stuck})["secure-input"], "fail")

    def test_caps_lock_not_mapped_to_right_control_fails(self) -> None:
        healthy = HEALTHY_OUTPUT[("hidutil", "property", "--get", "UserKeyMapping")]
        for name, mapping in (("none", "(\n)\n"), ("f18", healthy.replace("30064771300", "30064771181"))):
            with self.subTest(mapping=name):
                statuses = self.diagnose(**{"hidutil|property|--get|UserKeyMapping": mapping})
                self.assertEqual(statuses["caps-remap"], "fail")

    def test_stopped_skhd_fails(self) -> None:
        self.assertEqual(self.diagnose(**{f"launchctl|list|{doctor.SKHD_LABEL}": ""})["skhd"], "fail")

    def replace_link_with_file(self, target: str) -> None:
        live = self.home / target
        live.unlink()
        live.write_text("saved by the app\n")

    def test_zed_settings_replaced_by_the_app_warn(self) -> None:
        self.replace_link_with_file(".config/zed/settings.json")
        self.assertEqual(self.diagnose()["live-links"], "warn")

    def test_live_file_replaced_by_an_app_warns(self) -> None:
        live = self.home / ".config/ghostty/config"
        live.unlink()
        live.write_text("font-size = 18\n")
        self.assertEqual(self.diagnose()["live-links"], "warn")

    def test_command_output_that_is_not_utf8_is_still_read(self) -> None:
        self.assertEqual(doctor.run("printf", r"ok \235 end"), "ok \N{REPLACEMENT CHARACTER} end")

    def test_rex_files_are_checked_too(self) -> None:
        (self.home / ".config/rex/homie.lua").unlink()
        self.assertEqual(self.diagnose()["live-links"], "warn")


if __name__ == "__main__":
    unittest.main()

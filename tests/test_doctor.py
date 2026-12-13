from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import doctor  # noqa: E402


HEALTHY_OUTPUT = {
    ("omniwmctl", "ping"): "pong\n",
    ("launchctl", "list", doctor.SKHD_LABEL): '{\n\t"Label" = "x";\n\t"PID" = 98225;\n};\n',
    ("ioreg", "-l", "-w0"): '"IOConsoleLocked" = No\n',
    ("hidutil", "property", "--get", "UserKeyMapping"): (
        "(\n        {\n        HIDKeyboardModifierMappingDst = 30064771181;\n"
        "        HIDKeyboardModifierMappingSrc = 30064771129;\n    }\n)\n"
    ),
}


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        root = Path(self._directory.name)
        self.home, self.repo = root / "home", root / "repo"
        self.private = self.home / "homie-private"
        omniwm = '[general]\nsystemHyperTrigger = "Caps Lock"\n'
        (self.repo / "apps/omniwm").mkdir(parents=True)
        (self.repo / "apps/omniwm/settings.toml").write_text(omniwm)
        (self.repo / "config/rex").mkdir(parents=True)
        (self.repo / "config/rex/init.lua").write_text("-- rex\n")
        for target, source in doctor.live_files(self.repo):
            repo_file = self.repo / source
            repo_file.parent.mkdir(parents=True, exist_ok=True)
            if not repo_file.exists():
                repo_file.write_text(f"{source}\n")
            live = self.home / target
            live.parent.mkdir(parents=True, exist_ok=True)
            live.symlink_to(repo_file)

    def diagnose(self, profile: str = "zaki", **overrides: str) -> dict[str, str]:
        output = {**HEALTHY_OUTPUT, **{tuple(key.split("|")): value for key, value in overrides.items()}}
        results = doctor.check_stack(
            self.home, self.repo, runner=lambda *command: output.get(command, ""), profile=profile
        )
        return {name: status for status, name, _ in results}

    def test_healthy_stack_reports_no_problems(self) -> None:
        self.assertEqual(set(self.diagnose().values()), {"ok"})

    def test_stuck_secure_input_fails_and_names_the_holder(self) -> None:
        stuck = '"kCGSSessionSecureInputPID"=171\n'
        self.assertEqual(self.diagnose(**{"ioreg|-l|-w0": stuck})["secure-input"], "fail")

    def test_missing_f18_remap_fails_only_when_caps_lock_hyper_is_enabled(self) -> None:
        empty = "(\n)\n"
        self.assertEqual(self.diagnose(**{"hidutil|property|--get|UserKeyMapping": empty})["caps-remap"], "fail")

        (self.repo / "apps/omniwm/settings.toml").write_text('[general]\nsystemHyperTrigger = "None"\n')
        self.assertEqual(self.diagnose(**{"hidutil|property|--get|UserKeyMapping": empty})["caps-remap"], "ok")

    def test_stopped_services_fail(self) -> None:
        statuses = self.diagnose(**{"omniwmctl|ping": "", f"launchctl|list|{doctor.SKHD_LABEL}": ""})
        self.assertEqual((statuses["omniwm"], statuses["skhd"]), ("fail", "fail"))

    def replace_link_with_file(self, target: str) -> None:
        live = self.home / target
        live.unlink()
        live.write_text("saved by the app\n")

    def test_omniwm_and_zed_settings_replaced_by_the_app_warn(self) -> None:
        for target in (".config/omniwm/settings.toml", ".config/zed/settings.json"):
            with self.subTest(target=target):
                self.setUp()
                self.replace_link_with_file(target)
                self.assertEqual(self.diagnose()["live-links"], "warn")

    def test_cekat_leaves_zed_settings_alone(self) -> None:
        self.replace_link_with_file(".config/zed/settings.json")
        self.assertEqual(self.diagnose("zaki@cekat")["live-links"], "ok")
        self.assertNotIn("private-links", self.diagnose("zaki@cekat"))
        self.assertEqual(self.diagnose("zaki")["live-links"], "warn")

    def use_private_file(self) -> Path:
        files = {"zaki": [(".config/example/private.toml", "example/private.toml")]}
        patcher = mock.patch.object(doctor, "PRIVATE_FILES", files)
        patcher.start()
        self.addCleanup(patcher.stop)
        private_file = self.private / "example/private.toml"
        private_file.parent.mkdir(parents=True)
        private_file.write_text("work = true\n")
        live = self.home / ".config/example/private.toml"
        live.parent.mkdir(parents=True)
        live.symlink_to(private_file)
        return live

    def test_private_files_link_into_the_private_checkout(self) -> None:
        self.use_private_file()
        self.assertEqual(self.diagnose()["private-links"], "ok")
        self.assertNotIn("private-links", self.diagnose("zaki@windows"))

    def test_private_file_replaced_by_the_app_warns(self) -> None:
        self.use_private_file()
        self.replace_link_with_file(".config/example/private.toml")
        self.assertEqual(self.diagnose()["private-links"], "warn")

    def test_missing_private_checkout_warns(self) -> None:
        self.use_private_file().unlink()
        for path in sorted(self.private.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        self.private.rmdir()
        self.assertEqual(self.diagnose()["private-links"], "warn")

    def test_live_file_replaced_by_an_app_warns(self) -> None:
        live = self.home / ".config/ghostty/config"
        live.unlink()
        live.write_text("font-size = 18\n")
        self.assertEqual(self.diagnose()["live-links"], "warn")

    def test_rex_files_are_checked_too(self) -> None:
        (self.home / ".config/rex/init.lua").unlink()
        self.assertEqual(self.diagnose()["live-links"], "warn")


if __name__ == "__main__":
    unittest.main()

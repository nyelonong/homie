from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import doctor  # noqa: E402


CHECKOUT_STATUS = "git|--no-optional-locks|-C|{repo}|status|--porcelain|--branch"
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
        return {name: status for status, name, _ in self.report(**overrides)}

    def report(self, **overrides: str) -> list[tuple[str, str, str]]:
        overrides = {CHECKOUT_STATUS: "## main...origin/main\n", **overrides}
        commands = {tuple(key.format(repo=self.repo).split("|")): value for key, value in overrides.items()}
        output = {**HEALTHY_OUTPUT, **commands}
        return doctor.check_stack(self.home, self.repo, runner=lambda *command: output.get(command, ""))

    def checkout(self, status: str) -> dict[str, tuple[str, str]]:
        results = self.report(**{CHECKOUT_STATUS: status})
        return {name: (level, detail) for level, name, detail in results}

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

    def test_uncommitted_changes_warn_and_name_the_files(self) -> None:
        results = self.checkout("## main...origin/main\n M Brewfile\n?? config/new.toml\n")
        self.assertEqual(results["uncommitted"][0], "warn")
        self.assertIn("2 files: Brewfile, config/new.toml", results["uncommitted"][1])
        self.assertEqual(results["unpushed"][0], "ok")

    def test_many_uncommitted_changes_are_shortened(self) -> None:
        changes = "".join(f" M file{number}\n" for number in range(8))
        _, detail = self.checkout(f"## main...origin/main\n{changes}")["uncommitted"]
        self.assertIn("8 files: file0, file1, file2, file3, file4 and 3 more", detail)
        self.assertNotIn("file5", detail)

    def test_unpushed_commits_warn_with_their_count(self) -> None:
        for header in ("[ahead 2]", "[ahead 2, behind 1]"):
            with self.subTest(header=header):
                level, detail = self.checkout(f"## main...origin/main {header}\n")["unpushed"]
                self.assertEqual(level, "warn")
                self.assertIn("2 commits", detail)

    def test_checkout_that_is_only_behind_has_nothing_to_push(self) -> None:
        self.assertEqual(self.checkout("## main...origin/main [behind 3]\n")["unpushed"][0], "ok")

    def test_branch_without_an_upstream_ref_warns(self) -> None:
        for header in ("## topic", "## topic...origin/topic [gone]", "## HEAD (no branch)"):
            with self.subTest(header=header):
                level, detail = self.checkout(f"{header}\n")["unpushed"]
                self.assertEqual(level, "warn")
                self.assertIn("no upstream", detail)

    def test_unreadable_checkout_warns(self) -> None:
        results = self.checkout("")
        self.assertEqual((results["uncommitted"][0], results["unpushed"][0]), ("warn", "warn"))

    def test_real_checkout_status_is_understood(self) -> None:
        git = ("git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com")
        for command in (
            ("init", "--quiet", "--initial-branch=main"),
            ("add", "--all"),
            ("commit", "--quiet", "--message=one"),
            ("update-ref", "refs/remotes/origin/main", "HEAD"),
            ("config", "remote.origin.url", str(self.repo)),
            ("config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
            ("branch", "--quiet", "--set-upstream-to=origin/main"),
            ("commit", "--quiet", "--allow-empty", "--message=two"),
        ):
            subprocess.run((*git, *command), check=True)
        (self.repo / "new.txt").write_text("new\n")

        results = {name: detail for _, name, detail in doctor.check_checkout(self.repo)}

        self.assertIn("1 file: new.txt", results["uncommitted"])
        self.assertIn("1 commit ", results["unpushed"])

    def test_command_output_that_is_not_utf8_is_still_read(self) -> None:
        self.assertEqual(doctor.run("printf", r"ok \235 end"), "ok \N{REPLACEMENT CHARACTER} end")

    def test_rex_files_are_checked_too(self) -> None:
        (self.home / ".config/rex/homie.lua").unlink()
        self.assertEqual(self.diagnose()["live-links"], "warn")


if __name__ == "__main__":
    unittest.main()

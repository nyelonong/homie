from pathlib import Path
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gui_settings.py"
sys.path.insert(0, str(SCRIPT.parent))

import doctor  # noqa: E402
import gui_settings  # noqa: E402

REX = "com.superlogical.rex"
CLOCK = "com.apple.menuextra.clock"
FONT = "Workspace.terminalFontName"
SIZE = "Workspace.terminalFontPointSize"

FAKE_DEFAULTS = f"""#!{sys.executable}
import os, plistlib, sys
from pathlib import Path
action, domain, *rest = sys.argv[1:]
path = Path(os.environ["PREFERENCES"]) / domain
values = plistlib.loads(path.read_bytes()) if path.exists() else {{}}
if action == "export":
    sys.stdout.buffer.write(plistlib.dumps(values))
    sys.exit()
if action == "delete":
    del values[rest[0]]
elif not os.environ.get("IGNORE_WRITES"):
    values[rest[0]] = plistlib.loads(rest[1].encode())
path.write_bytes(plistlib.dumps(values))
"""


class GuiSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.root / "repo"
        self.file = self.repo / "apps/macos/settings.json"
        self.base = self.root / ".local/state/homie/gui-settings.json"
        self.preferences = self.root / "preferences"
        self.bin = self.root / "bin"
        for path in (self.file.parent, self.preferences, self.bin):
            path.mkdir(parents=True)
        self.fake("defaults", FAKE_DEFAULTS)
        self.fake("pgrep", '#!/bin/sh\n[ -n "$REX_OPEN" ]\n')
        self.git("init", "-q", "-b", "main")
        self.stored = {CLOCK: {"ShowDate": 1}, REX: {FONT: "Menlo", SIZE: 14.0}}
        self.write_repo(self.stored)
        self.commit_all("start")
        for domain, values in self.stored.items():
            self.change(domain, **values)
        self.assertEqual(self.run_action("apply"), (0, ""))

    def fake(self, name: str, text: str) -> None:
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def environment(self, **extra: str) -> dict[str, str]:
        return {
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(self.root),
            "PREFERENCES": str(self.preferences),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            **{f"GIT_{role}_{part}": "test@example.com" for role in ("AUTHOR", "COMMITTER") for part in ("NAME", "EMAIL")},
            **extra,
        }

    def git(self, *arguments: str) -> str:
        command = ["git", "-C", str(self.repo), *arguments]
        return subprocess.run(command, env=self.environment(), check=True, capture_output=True, text=True).stdout.strip()

    def commit_all(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def commits(self) -> list[str]:
        return self.git("log", "--format=%s").splitlines()

    def write_repo(self, settings: object) -> None:
        self.file.write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n")

    def read_repo(self) -> dict:
        return json.loads(self.file.read_text())

    def live(self, domain: str) -> dict:
        path = self.preferences / domain
        return plistlib.loads(path.read_bytes()) if path.exists() else {}

    def change(self, domain: str, **values: object) -> None:
        (self.preferences / domain).write_bytes(plistlib.dumps({**self.live(domain), **values}))

    def run_action(self, action: str, **extra: str) -> tuple[int, str]:
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), action, "--repo", str(self.repo)],
            env=self.environment(**extra),
            capture_output=True,
            text=True,
        )
        return result.returncode, result.stdout + result.stderr

    def test_a_change_in_the_app_is_saved_and_committed(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        self.assertEqual(self.run_action("check")[0], 1)
        self.assertEqual(self.run_action("record")[0], 0)
        self.assertEqual(self.read_repo()[REX][FONT], "Monaco")
        self.assertEqual(self.commits()[0], "chore: record settings changed in apps (rex terminalFontName)")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.run_action("record"), (0, ""))
        self.assertEqual(len(self.commits()), 2)

    def test_the_commit_leaves_other_edits_alone(self) -> None:
        (self.repo / "note").write_text("draft")
        self.change(REX, **{SIZE: 15.0})
        self.run_action("record")
        self.assertEqual(self.git("show", "--format=", "--name-only", "HEAD"), "apps/macos/settings.json")
        self.assertEqual(self.git("status", "--porcelain"), "?? note")
        self.assertIsInstance(self.read_repo()[REX][SIZE], float)

    def test_nothing_changes_while_the_commit_is_not_possible(self) -> None:
        def staged() -> None:
            (self.repo / "note").write_text("draft")
            self.git("add", "note")

        def merging() -> None:
            self.git("reset", "-q")
            (self.repo / ".git/MERGE_HEAD").write_text("")

        def locked() -> None:
            (self.repo / ".git/MERGE_HEAD").unlink()
            (self.repo / ".git/index.lock").write_text("")

        def other_branch() -> None:
            (self.repo / ".git/index.lock").unlink()
            self.git("switch", "-q", "-c", "other")

        self.change(REX, **{FONT: "Monaco"})
        base = self.base.read_text()
        situations = {"staged": staged, "merge or rebase": merging, "cannot commit": locked, "not on main": other_branch}
        for reason, prepare in situations.items():
            with self.subTest(reason=reason):
                prepare()
                status, output = self.run_action("record")
                self.assertEqual(status, 1)
                self.assertIn(reason, output)
                self.assertEqual(self.read_repo(), self.stored)
                self.assertEqual(self.base.read_text(), base)
                self.assertEqual(self.commits(), ["start"])
        self.git("switch", "-q", "main")
        self.assertEqual(self.run_action("record")[0], 0)
        self.assertEqual(self.read_repo()[REX][FONT], "Monaco")

    def test_the_base_waits_for_a_value_that_is_not_committed_yet(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        self.write_repo({**self.stored, REX: {FONT: "Monaco", SIZE: 14.0}})
        self.assertEqual(self.run_action("record"), (0, ""))
        self.assertEqual(json.loads(self.base.read_text())[REX][FONT], "Menlo")

    def test_an_interrupted_commit_puts_the_file_back(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        machine = gui_settings.Machine.__new__(gui_settings.Machine)
        machine.repo, machine.file, machine.base_file = self.repo, self.file, self.base
        machine.stored, machine.base = gui_settings.load(self.file), gui_settings.load(self.base)
        machine.loaded = self.file.read_bytes()
        machine.live = {REX: {FONT: "Monaco"}}
        machine.changes = gui_settings.Changes(in_app=[(REX, FONT)])
        real_git = gui_settings.git

        def interrupted(repo: Path, *arguments: str) -> object:
            if arguments[0] == "commit":
                raise KeyboardInterrupt
            return real_git(repo, *arguments)

        with mock.patch.object(gui_settings, "git", interrupted), self.assertRaises(KeyboardInterrupt):
            machine.record()
        self.assertEqual(self.read_repo(), self.stored)

    def test_a_pull_during_the_record_is_kept(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        pulled = {**self.stored, CLOCK: {"ShowDate": 9}}
        self.fake("defaults-real", FAKE_DEFAULTS)
        self.fake("pull", f"""#!/bin/sh
cd '{self.repo}' && rm '{self.bin}/pull' && cp '{self.root}/pulled' {gui_settings.SETTINGS} && git commit -qam pulled
""")
        (self.root / "pulled").write_text(json.dumps(pulled))
        self.fake("defaults", """#!/bin/sh
if command -v pull >/dev/null; then pull; fi
exec defaults-real "$@"
""")
        status, output = self.run_action("record")
        self.assertEqual(status, 1)
        self.assertIn("changed while", output)
        self.assertEqual(self.read_repo(), pulled)
        self.assertEqual(self.commits(), ["pulled", "start"])

    def test_doctor_reports_each_state(self) -> None:
        def report() -> tuple[str, str, str]:
            with mock.patch.dict(os.environ, self.environment(), clear=True):
                return doctor.check_gui_settings(self.root, self.repo)

        self.assertEqual(report()[0], "ok")
        self.change(REX, **{FONT: "Monaco"})
        self.assertEqual(report()[0], "warn")
        self.assertIn("make record", report()[2])
        self.run_action("record")
        self.write_repo(self.stored)
        self.assertIn("not applied to this Mac", report()[2])

    def test_hand_edits_are_never_committed(self) -> None:
        self.write_repo({**self.stored, CLOCK: {}})
        self.change(REX, **{FONT: "Monaco"})
        status, output = self.run_action("record")
        self.assertEqual(status, 1)
        self.assertIn("edits that are not committed", output)
        self.assertEqual(self.read_repo(), {**self.stored, CLOCK: {}})
        self.assertEqual(self.commits(), ["start"])

    def test_a_change_in_the_repository_is_applied_and_never_recorded_over(self) -> None:
        self.write_repo({**self.stored, CLOCK: {"ShowDate": 2}})
        self.assertEqual(self.run_action("record"), (0, ""))
        self.assertEqual(self.read_repo()[CLOCK]["ShowDate"], 2)
        self.assertEqual(self.run_action("check")[0], 0)
        self.assertEqual(self.run_action("apply")[0], 0)
        self.assertEqual(self.live(CLOCK), {"ShowDate": 2})

    def test_rex_settings_wait_until_rex_is_closed(self) -> None:
        self.write_repo({**self.stored, REX: {FONT: "Monaco", SIZE: 14.0}})
        status, output = self.run_action("apply", REX_OPEN="1")
        self.assertEqual(status, 0)
        self.assertIn("quit Rex", output)
        self.assertEqual(self.live(REX)[FONT], "Menlo")
        self.commit_all("font")
        self.change(CLOCK, ShowDate=2)
        self.run_action("record")
        self.assertEqual(self.commits()[0], "chore: record settings changed in apps (clock ShowDate)")
        self.assertEqual(self.read_repo(), {CLOCK: {"ShowDate": 2}, REX: {FONT: "Monaco", SIZE: 14.0}})
        self.run_action("apply")
        self.assertEqual(self.live(REX)[FONT], "Monaco")

    def test_a_change_on_both_sides_stops_everything(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        self.write_repo({**self.stored, REX: {FONT: "Courier", SIZE: 14.0}})
        for action in ("record", "check", "apply"):
            with self.subTest(action=action):
                status, output = self.run_action(action)
                self.assertEqual(status, 1)
                self.assertIn("changed both", output)
        self.assertEqual(self.read_repo()[REX][FONT], "Courier")
        self.assertEqual(self.live(REX)[FONT], "Monaco")

    def test_apply_never_overwrites_an_unrecorded_change(self) -> None:
        self.change(REX, **{FONT: "Monaco"})
        status, output = self.run_action("apply")
        self.assertEqual(status, 1)
        self.assertIn("make record", output)
        self.assertEqual(self.live(REX)[FONT], "Monaco")

    def test_a_new_mac_takes_the_values_of_the_repository(self) -> None:
        self.base.unlink()
        (self.preferences / CLOCK).unlink()
        self.change(REX, **{FONT: "Courier", "Workspace.tabStyle": "rounded"})
        status, output = self.run_action("record")
        self.assertEqual(status, 0)
        self.assertIn("before the first make switch", output)
        self.assertFalse(self.base.exists())
        self.assertEqual(self.run_action("check")[0], 0)
        self.assertEqual(self.run_action("apply")[0], 0)
        self.assertEqual(self.live(CLOCK), {"ShowDate": 1})
        self.assertEqual(self.live(REX)[FONT], "Menlo")
        self.assertEqual(self.run_action("record"), (0, ""))
        self.assertEqual(self.read_repo(), self.stored)

    def test_a_change_while_the_first_values_wait_for_rex_is_a_conflict(self) -> None:
        self.base.unlink()
        self.change(REX, **{FONT: "Courier"})
        self.run_action("apply", REX_OPEN="1")
        self.change(REX, **{FONT: "Monaco"})
        status, output = self.run_action("apply")
        self.assertEqual(status, 1)
        self.assertIn("changed both", output)
        self.assertEqual(self.live(REX)[FONT], "Monaco")

    def test_a_new_setting_that_both_macs_changed_is_a_conflict(self) -> None:
        self.change(REX, **{"Workspace.tabStyle": "rounded"})
        self.write_repo({**self.stored, REX: {**self.stored[REX], "Workspace.tabStyle": "square"}})
        status, output = self.run_action("apply")
        self.assertEqual(status, 1)
        self.assertIn("changed both", output)
        self.assertEqual(self.live(REX)["Workspace.tabStyle"], "rounded")

    def test_a_path_in_a_known_setting_stays_on_this_mac(self) -> None:
        self.change(REX, **{FONT: "/Users/someone/font"})
        status, output = self.run_action("record")
        self.assertEqual(status, 0)
        self.assertIn("kept on this Mac only", output)
        self.assertNotIn("someone", output)
        self.assertEqual(self.commits(), ["start"])
        self.assertEqual(self.run_action("apply")[0], 0)
        self.assertEqual(self.live(REX)[FONT], "/Users/someone/font")

    def test_new_settings_are_recorded_without_state_or_private_text(self) -> None:
        self.change(
            REX,
            **{
                "Workspace.tabStyle": "rounded",
                "Workspace.sidebarWidth": 300.0,
                "Workspace.wallpaper": "/Users/someone/picture.png",
                "Workspace.lastFocusedSession": b"bytes",
                "RexSync.servers": "shop",
            },
        )
        self.run_action("record")
        self.assertEqual(self.read_repo()[REX], {**self.stored[REX], "Workspace.tabStyle": "rounded"})

    def test_a_removed_setting_is_recorded_as_null_and_removed_elsewhere(self) -> None:
        (self.preferences / CLOCK).unlink()
        self.run_action("record")
        self.assertEqual(self.read_repo()[CLOCK], {"ShowDate": None})
        self.git("revert", "--no-edit", "HEAD")
        self.run_action("apply")
        self.assertEqual(self.live(CLOCK), {"ShowDate": 1})
        self.git("revert", "--no-edit", "HEAD")
        self.run_action("apply")
        self.assertEqual(self.live(CLOCK), {})

    def test_automatic_appearance_is_kept_while_macos_switches_the_style(self) -> None:
        appearance = {"AppleInterfaceStyle": "Dark", "AppleInterfaceStyleSwitchesAutomatically": True}
        self.write_repo({**self.stored, "NSGlobalDomain": appearance})
        self.assertEqual(self.run_action("apply")[0], 0)
        self.assertEqual(self.live("NSGlobalDomain"), appearance)
        self.commit_all("appearance")
        (self.preferences / "NSGlobalDomain").unlink()
        self.change("NSGlobalDomain", AppleInterfaceStyleSwitchesAutomatically=True)
        self.assertEqual(self.run_action("record"), (0, ""))
        self.assertEqual(self.read_repo()["NSGlobalDomain"], appearance)

        (self.preferences / "NSGlobalDomain").unlink()
        self.assertEqual(self.run_action("record")[0], 0)
        light = {"AppleInterfaceStyle": None, "AppleInterfaceStyleSwitchesAutomatically": None}
        self.assertEqual(self.read_repo()["NSGlobalDomain"], light)
        self.run_action("apply")
        self.assertEqual(self.live("NSGlobalDomain"), {})

    def test_a_fixed_style_from_the_repository_ends_automatic_mode_in_one_switch(self) -> None:
        style, automatic = "AppleInterfaceStyle", "AppleInterfaceStyleSwitchesAutomatically"
        for shown in ("Dark", None):
            for wanted in ("Dark", None):
                with self.subTest(shown=shown, wanted=wanted):
                    self.base.unlink()
                    (self.preferences / "NSGlobalDomain").unlink(missing_ok=True)
                    self.write_repo({**self.stored, "NSGlobalDomain": {style: "Dark", automatic: True}})
                    self.assertEqual(self.run_action("apply")[0], 0)
                    (self.preferences / "NSGlobalDomain").unlink()
                    self.change("NSGlobalDomain", **{automatic: True}, **({style: shown} if shown else {}))
                    self.write_repo({**self.stored, "NSGlobalDomain": {style: wanted, automatic: None}})
                    self.assertEqual(self.run_action("apply")[0], 0)
                    self.assertEqual(self.live("NSGlobalDomain"), {style: wanted} if wanted else {})
                    self.assertEqual(self.run_action("check"), (0, ""))

    def test_a_value_that_macos_drops_is_an_error(self) -> None:
        self.write_repo({**self.stored, CLOCK: {"ShowDate": 2}})
        status, output = self.run_action("apply", IGNORE_WRITES="1")
        self.assertEqual(status, 1)
        self.assertIn("did not keep", output)
        self.assertEqual(json.loads(self.base.read_text())[CLOCK]["ShowDate"], 1)

    def test_a_damaged_file_is_never_overwritten(self) -> None:
        self.file.write_text("{")
        self.change(REX, **{FONT: "Monaco"})
        self.assertEqual(self.run_action("record")[0], 1)
        self.assertEqual(self.file.read_text(), "{")


if __name__ == "__main__":
    unittest.main()

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
DARWIN_ONLY = {
    ".config/ghostty/config",
    ".skhdrc",
}
ZED_SETTINGS = ".config/zed/settings.json"
SHARED = {
    ".claude/statusline-command.sh",
    ".config/starship.toml",
    ".config/helix/config.toml",
    ".config/helix/languages.toml",
    ".config/zed/keymap.json",
}


def nix_eval(attribute: str, *extra: str) -> str:
    return subprocess.run(
        ["nix", "eval", *extra, f".#homeConfigurations.{attribute}"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def nix_build(attribute: str) -> str:
    return subprocess.run(
        ["nix", "build", "--no-link", "--print-out-paths", f".#homeConfigurations.{attribute}"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


# Nix can build only the profile of this platform, and Home Manager activates with that profile's bash.
NATIVE, NATIVE_HOME = ("mac", "/Users/zaki") if sys.platform == "darwin" else ("wsl", "/home/zaki")


def activation_bash() -> str:
    return nix_build(f'"{NATIVE}".pkgs.bash.out') + "/bin/bash"


class LiveConfigTest(unittest.TestCase):
    def live_files(self, profile: str) -> dict[str, str]:
        return json.loads(nix_eval(f'"{profile}".config.homie.liveFiles', "--json"))

    def test_profiles_link_the_expected_files(self) -> None:
        rex = {f".config/rex/{path.name}" for path in (REPO_ROOT / "config/rex").iterdir() if path.is_file()}
        expected = {
            "mac": SHARED | DARWIN_ONLY | rex | {ZED_SETTINGS},
            "wsl": SHARED | {ZED_SETTINGS},
        }
        for profile, targets in expected.items():
            with self.subTest(profile=profile):
                self.assertEqual(set(self.live_files(profile)), targets)

    def test_every_linked_file_exists_in_the_repository(self) -> None:
        for profile in ("mac", "wsl"):
            for target, source in self.live_files(profile).items():
                with self.subTest(profile=profile, target=target):
                    self.assertTrue((REPO_ROOT / source).is_file(), source)

    def test_checkout_defaults_to_homie_in_home(self) -> None:
        for profile, home in (("mac", "/Users/zaki"), ("wsl", "/home/zaki")):
            with self.subTest(profile=profile):
                checkout = nix_eval(f'"{profile}".config.homie.checkout', "--raw")
                self.assertEqual(checkout, f"{home}/homie")

    def test_no_profile_links_private_files_today(self) -> None:
        for profile in ("mac", "wsl"):
            with self.subTest(profile=profile):
                private = json.loads(nix_eval(f'"{profile}".config.homie.privateFiles', "--json"))
                self.assertEqual(private, {})

    def test_private_checkout_defaults_to_homie_private_in_home(self) -> None:
        checkout = nix_eval('"mac".config.homie.privateCheckout', "--raw")
        self.assertEqual(checkout, "/Users/zaki/homie-private")

    def test_public_repository_holds_no_private_file(self) -> None:
        # The private files live only in the private checkout; this repository just names the path.
        self.assertFalse((REPO_ROOT / "zed/settings.json").exists())

    def test_link_points_outside_the_store(self) -> None:
        built = nix_build(f'"{NATIVE}".config.home.file.".config/starship.toml".source')
        self.assertEqual(os.readlink(built), f"{NATIVE_HOME}/homie/config/starship.toml")


class AdoptionTest(unittest.TestCase):
    """The activation step that runs before Home Manager places the links."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.bash = activation_bash()
        cls.snippet = nix_eval('"mac".config.home.activation.adoptLiveFiles.data', "--raw")

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.home = root / "home"
        self.checkout = root / "checkout"
        for path in [path for folder in ("config", "apps", "claude") for path in (REPO_ROOT / folder).rglob("*")]:
            if path.is_file():
                copy = self.checkout / path.relative_to(REPO_ROOT)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(path.read_bytes())
        (self.checkout / ".skhdrc").write_bytes((REPO_ROOT / ".skhdrc").read_bytes())
        self.live = self.home / ".config/ghostty/config"
        self.repo_file = self.checkout / "config/ghostty/config"

    def adopt(self) -> subprocess.CompletedProcess[str]:
        snippet = self.snippet.replace("/Users/zaki/homie", str(self.checkout))
        return subprocess.run(
            [self.bash, "-euo", "pipefail", "-c", snippet],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def test_missing_live_files_are_left_for_home_manager(self) -> None:
        self.assertEqual(self.adopt().returncode, 0)
        self.assertFalse(self.live.exists())

    def test_old_seed_matching_the_checkout_is_removed(self) -> None:
        self.live.parent.mkdir(parents=True)
        self.live.write_bytes(self.repo_file.read_bytes())

        self.assertEqual(self.adopt().returncode, 0)
        self.assertFalse(self.live.exists())

    def test_unsaved_edits_stop_the_switch_and_stay_in_place(self) -> None:
        self.live.parent.mkdir(parents=True)
        self.live.write_text("font-size = 42\n")

        result = self.adopt()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(self.live), result.stderr)
        self.assertIn(".homie-backup", result.stderr)
        self.assertEqual(self.live.read_text(), "font-size = 42\n")

    def test_existing_links_are_left_alone(self) -> None:
        self.live.parent.mkdir(parents=True)
        self.live.symlink_to(self.repo_file)

        self.assertEqual(self.adopt().returncode, 0)
        self.assertTrue(self.live.is_symlink())

    def test_missing_checkout_file_stops_the_switch(self) -> None:
        self.repo_file.unlink()

        result = self.adopt()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("homie.checkout", result.stderr)


class PrivateAdoptionTest(unittest.TestCase):
    """A profile with homie.zed.settings = "private" links Zed into the private checkout."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.bash = activation_bash()
        cls.snippet = subprocess.run(
            [
                "nix",
                "eval",
                "--impure",
                "--raw",
                "--expr",
                "let flake = builtins.getFlake (toString ./.); "
                'home = flake.homeConfigurations."mac".extendModules '
                '{ modules = [ { homie.zed.settings = "private"; } ]; }; '
                "in home.config.home.activation.adoptLiveFiles.data",
            ],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.home = root / "home"
        self.checkout = root / "checkout"
        self.private = root / "private"
        for path in [path for folder in ("config", "apps", "claude") for path in (REPO_ROOT / folder).rglob("*")]:
            if path.is_file():
                copy = self.checkout / path.relative_to(REPO_ROOT)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(path.read_bytes())
        (self.checkout / ".skhdrc").write_bytes((REPO_ROOT / ".skhdrc").read_bytes())
        self.live = self.home / ZED_SETTINGS
        self.private_file = self.private / "zed/settings.json"

    def adopt(self) -> subprocess.CompletedProcess[str]:
        snippet = self.snippet.replace("/Users/zaki/homie-private", str(self.private))
        snippet = snippet.replace("/Users/zaki/homie", str(self.checkout))
        return subprocess.run(
            [self.bash, "-euo", "pipefail", "-c", snippet],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def write_live(self, text: str) -> None:
        self.live.parent.mkdir(parents=True, exist_ok=True)
        self.live.write_text(text)

    def test_missing_private_checkout_stops_the_switch(self) -> None:
        self.write_live('{"work": true}\n')

        result = self.adopt()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("put the private config checkout there", result.stderr)
        self.assertEqual(self.live.read_text(), '{"work": true}\n')

    def test_existing_work_settings_move_into_the_private_checkout(self) -> None:
        self.private.mkdir()
        self.write_live('{"work": true}\n')

        self.assertEqual(self.adopt().returncode, 0)
        self.assertFalse(self.live.exists())
        self.assertEqual(self.private_file.read_text(), '{"work": true}\n')

    def test_nothing_moves_when_another_file_stops_the_switch(self) -> None:
        self.private.mkdir()
        self.write_live('{"work": true}\n')
        ghostty = self.home / ".config/ghostty/config"
        ghostty.parent.mkdir(parents=True)
        ghostty.write_text("font-size = 42\n")

        self.assertNotEqual(self.adopt().returncode, 0)
        self.assertEqual(self.live.read_text(), '{"work": true}\n')
        self.assertFalse(self.private_file.exists())

    def test_missing_private_file_without_live_settings_stops_the_switch(self) -> None:
        self.private.mkdir()

        result = self.adopt()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("add it to the private config checkout", result.stderr)

    def test_differing_live_settings_stop_the_switch(self) -> None:
        self.private_file.parent.mkdir(parents=True)
        self.private_file.write_text('{"work": "committed"}\n')
        self.write_live('{"work": "unsaved"}\n')

        self.assertNotEqual(self.adopt().returncode, 0)
        self.assertEqual(self.live.read_text(), '{"work": "unsaved"}\n')

    def test_existing_private_link_is_left_alone(self) -> None:
        self.private_file.parent.mkdir(parents=True)
        self.private_file.write_text("{}\n")
        self.live.parent.mkdir(parents=True)
        self.live.symlink_to(self.private_file)

        self.assertEqual(self.adopt().returncode, 0)
        self.assertTrue(self.live.is_symlink())


class RexInitTest(unittest.TestCase):
    LOAD = 'require("homie")\n'

    @classmethod
    def setUpClass(cls) -> None:
        cls.bash = activation_bash()
        cls.snippet = nix_eval('"mac".config.home.activation.loadHomieInRex.data', "--raw")

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.init = self.home / ".config/rex/init.lua"

    def activate(self, **env: str) -> None:
        subprocess.run(
            [self.bash, "-euo", "pipefail", "-c", self.snippet],
            env={**os.environ, "HOME": str(self.home), **env},
            check=True,
        )

    def test_missing_file_is_created(self) -> None:
        self.activate()
        self.assertEqual(self.init.read_text(), self.LOAD)

    def test_lines_of_other_programs_stay_below(self) -> None:
        self.init.parent.mkdir(parents=True)
        self.init.write_text("-- >>> leaf >>>\n-- open: idle\n-- <<< leaf <<<\n")

        self.activate()
        self.activate()

        self.assertEqual(self.init.read_text(), self.LOAD + "-- >>> leaf >>>\n-- open: idle\n-- <<< leaf <<<\n")
        self.assertEqual([path.name for path in self.init.parent.iterdir()], ["init.lua"])

    def test_dangling_link_becomes_a_plain_file(self) -> None:
        self.init.parent.mkdir(parents=True)
        self.init.symlink_to(self.home / "gone.lua")

        self.activate()

        self.assertFalse(self.init.is_symlink())
        self.assertFalse((self.home / "gone.lua").exists())
        self.assertEqual(self.init.read_text(), self.LOAD)

    def test_dry_run_writes_nothing(self) -> None:
        self.activate(DRY_RUN="1")
        self.assertFalse(self.init.exists())

    def test_the_repository_does_not_own_init_lua(self) -> None:
        self.assertFalse((REPO_ROOT / "config/rex/init.lua").exists())


if __name__ == "__main__":
    unittest.main()

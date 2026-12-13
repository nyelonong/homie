import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
DARWIN_ONLY = {
    ".config/ghostty/config",
    ".config/herdr/config.toml",
    ".skhdrc",
    ".config/omniwm/settings.toml",
}
ZED_SETTINGS = ".config/zed/settings.json"
SHARED = {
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


class LiveConfigTest(unittest.TestCase):
    def live_files(self, profile: str) -> dict[str, str]:
        return json.loads(nix_eval(f'"{profile}".config.homie.liveFiles', "--json"))

    def test_profiles_link_the_expected_files(self) -> None:
        rex = {f".config/rex/{path.name}" for path in (REPO_ROOT / "config/rex").iterdir() if path.is_file()}
        expected = {
            "zaki": SHARED | DARWIN_ONLY | rex | {ZED_SETTINGS},
            "zaki@cekat": SHARED | DARWIN_ONLY | rex,
            "zaki@windows": SHARED | {ZED_SETTINGS},
        }
        for profile, targets in expected.items():
            with self.subTest(profile=profile):
                self.assertEqual(set(self.live_files(profile)), targets)

    def test_every_linked_file_exists_in_the_repository(self) -> None:
        for profile in ("zaki", "zaki@cekat", "zaki@windows"):
            for target, source in self.live_files(profile).items():
                with self.subTest(profile=profile, target=target):
                    self.assertTrue((REPO_ROOT / source).is_file(), source)

    def test_checkout_defaults_to_homie_in_home(self) -> None:
        for profile, home in (("zaki", "/Users/zaki"), ("zaki@windows", "/home/zaki")):
            with self.subTest(profile=profile):
                checkout = nix_eval(f'"{profile}".config.homie.checkout', "--raw")
                self.assertEqual(checkout, f"{home}/homie")

    def test_link_points_outside_the_store(self) -> None:
        # Only the native Linux profile can be built here; Darwin profiles share the same module.
        built = subprocess.run(
            [
                "nix",
                "build",
                "--no-link",
                "--print-out-paths",
                '.#homeConfigurations."zaki@windows".config.home.file.".config/starship.toml".source',
            ],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(os.readlink(built), "/home/zaki/homie/config/starship.toml")


class AdoptionTest(unittest.TestCase):
    """The activation step that runs before Home Manager places the links."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.snippet = nix_eval('"zaki".config.home.activation.adoptLiveFiles.data', "--raw")

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.home = root / "home"
        self.checkout = root / "checkout"
        for path in [*(REPO_ROOT / "config").rglob("*"), *(REPO_ROOT / "apps").rglob("*")]:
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
            ["bash", "-euo", "pipefail", "-c", snippet],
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


if __name__ == "__main__":
    unittest.main()

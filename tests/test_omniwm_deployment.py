from pathlib import Path
import json
import os
import stat
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
SEED = REPO_ROOT / "apps/omniwm/settings.toml"


class OmniWMDeploymentTest(unittest.TestCase):
    def test_live_settings_link_into_the_checkout(self) -> None:
        files = json.loads(
            subprocess.run(
                ["nix", "eval", "--json", '.#homeConfigurations."zaki".config.homie.liveFiles'],
                cwd=REPO_ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        )
        self.assertEqual(files[".config/omniwm/settings.toml"], "apps/omniwm/settings.toml")

    def test_deploy_through_a_link_restores_the_repository_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            checkout_file = root / "checkout/apps/omniwm/settings.toml"
            checkout_file.parent.mkdir(parents=True)
            checkout_file.write_text("hand edit\n")
            live = home / ".config/omniwm/settings.toml"
            live.parent.mkdir(parents=True)
            live.symlink_to(checkout_file)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            # OmniWM writes its in-memory state on quit, through the link.
            self.write_executable(
                fake_bin / "pkill",
                '#!/bin/sh\nprintf "old app state\\n" > "$HOME/.config/omniwm/settings.toml"\n',
            )
            self.write_executable(fake_bin / "pgrep", "#!/bin/sh\nexit 1\n")
            self.write_executable(fake_bin / "open", "#!/bin/sh\nexit 0\n")

            subprocess.run(
                ["make", "omniwm-deploy"],
                cwd=REPO_ROOT,
                env={**os.environ, "HOME": str(home), "PATH": f"{fake_bin}:{os.environ['PATH']}"},
                check=True,
                capture_output=True,
            )

            self.assertTrue(live.is_symlink())
            self.assertEqual(checkout_file.read_bytes(), SEED.read_bytes())

    def test_deploy_preserves_the_seed_across_app_shutdown(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            live = home / ".config/omniwm/settings.toml"
            live.parent.mkdir(parents=True)
            live.write_text("current app state\n")
            events = root / "events"
            fake_bin = root / "bin"
            fake_bin.mkdir()
            self.write_executable(
                fake_bin / "pkill",
                '#!/bin/sh\nprintf "stop\\n" >> "$OMNIWM_TEST_EVENTS"\nprintf "old app state\\n" > "$HOME/.config/omniwm/settings.toml"\n',
            )
            self.write_executable(fake_bin / "pgrep", "#!/bin/sh\nexit 1\n")
            self.write_executable(
                fake_bin / "open",
                '#!/bin/sh\nprintf "open\\n" >> "$OMNIWM_TEST_EVENTS"\n',
            )

            subprocess.run(
                ["make", "omniwm-deploy"],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "HOME": str(home),
                    "OMNIWM_TEST_EVENTS": str(events),
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
                check=True,
            )

            self.assertEqual(live.read_bytes(), SEED.read_bytes())
            self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o644)
            self.assertEqual(events.read_text(), "stop\nopen\n")

    def test_deploy_fails_before_copy_when_app_does_not_stop(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            live = home / ".config/omniwm/settings.toml"
            live.parent.mkdir(parents=True)
            live.write_text("current app state\n")
            events = root / "events"
            fake_bin = root / "bin"
            fake_bin.mkdir()
            self.write_executable(
                fake_bin / "pkill",
                '#!/bin/sh\nprintf "stop\\n" >> "$OMNIWM_TEST_EVENTS"\n',
            )
            self.write_executable(fake_bin / "pgrep", "#!/bin/sh\nexit 0\n")
            self.write_executable(fake_bin / "sleep", "#!/bin/sh\nexit 0\n")
            self.write_executable(
                fake_bin / "open",
                '#!/bin/sh\nprintf "open\\n" >> "$OMNIWM_TEST_EVENTS"\n',
            )

            result = subprocess.run(
                ["make", "omniwm-deploy"],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "HOME": str(home),
                    "OMNIWM_TEST_EVENTS": str(events),
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("OmniWM did not stop", result.stderr)
            self.assertEqual(live.read_text(), "current app state\n")
            self.assertEqual(events.read_text(), "stop\n")

    def write_executable(self, path: Path, content: str) -> None:
        path.write_text(content)
        path.chmod(0o755)


if __name__ == "__main__":
    unittest.main()

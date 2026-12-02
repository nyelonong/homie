import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = REPO_ROOT / "apps/rex"
SEEDS = sorted(SEED_DIR.glob("*.lua"))


class RexDeploymentTest(unittest.TestCase):
    def activation(self) -> str:
        return subprocess.run(
            [
                "nix",
                "eval",
                "--raw",
                '.#homeConfigurations."zaki".config.home.activation.seedRex.data',
            ],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def run_activation(self, home: Path) -> None:
        subprocess.run(
            ["bash", "-c", self.activation()],
            cwd=REPO_ROOT,
            env={**os.environ, "HOME": str(home)},
            check=True,
        )

    def run_make(self, target: str, home: Path, cwd: Path = REPO_ROOT) -> None:
        subprocess.run(
            ["make", target],
            cwd=cwd,
            env={**os.environ, "HOME": str(home)},
            check=True,
            capture_output=True,
            text=True,
        )

    def test_activation_seeds_writable_regular_files(self) -> None:
        for initial_state in ("missing", "symlink"):
            with self.subTest(initial_state=initial_state), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                live_dir = home / ".config/rex"
                if initial_state == "symlink":
                    live_dir.mkdir(parents=True)
                    for seed in SEEDS:
                        (live_dir / seed.name).symlink_to(seed)

                self.run_activation(home)

                for seed in SEEDS:
                    live = live_dir / seed.name
                    self.assertFalse(live.is_symlink())
                    self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o644)
                    self.assertEqual(live.read_bytes(), seed.read_bytes())

    def test_activation_preserves_live_edits_and_extra_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            live_dir = home / ".config/rex"
            live_dir.mkdir(parents=True)
            (live_dir / "init.lua").write_text('dofile("leaf")\n')
            plugin = live_dir / "plugins/leaf/init.lua"
            plugin.parent.mkdir(parents=True)
            plugin.write_text("return {}\n")

            self.run_activation(home)

            self.assertEqual((live_dir / "init.lua").read_text(), 'dofile("leaf")\n')
            self.assertEqual(plugin.read_text(), "return {}\n")

    def test_deploy_pushes_the_seed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            live = home / ".config/rex/init.lua"
            live.parent.mkdir(parents=True)
            live.write_text("-- edited\n")

            self.run_make("rex-deploy", home)

            for seed in SEEDS:
                self.assertEqual((home / ".config/rex" / seed.name).read_bytes(), seed.read_bytes())

    def test_harvest_pulls_live_edits_into_the_seed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = root / "checkout"
            home = root / "home"
            (checkout / "apps/rex").mkdir(parents=True)
            (home / ".config/rex").mkdir(parents=True)
            for seed in SEEDS:
                (checkout / "apps/rex" / seed.name).write_bytes(seed.read_bytes())
                (home / ".config/rex" / seed.name).write_bytes(seed.read_bytes())
            (checkout / "Makefile").write_bytes((REPO_ROOT / "Makefile").read_bytes())
            (home / ".config/rex/init.lua").write_text('dofile("leaf")\n')

            self.run_make("rex-harvest", home, cwd=checkout)

            self.assertEqual((checkout / "apps/rex/init.lua").read_text(), 'dofile("leaf")\n')
            for seed in SEEDS:
                if seed.name != "init.lua":
                    self.assertEqual((checkout / "apps/rex" / seed.name).read_bytes(), seed.read_bytes())


if __name__ == "__main__":
    unittest.main()

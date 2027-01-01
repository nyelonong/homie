import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def nix_raw(attribute: str) -> str:
    return subprocess.run(
        ["nix", "eval", "--raw", f".#{attribute}"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


class ProfileBoundaryTest(unittest.TestCase):
    def config_has(self, profile: str, path: str, name: str) -> bool:
        target = f'.#homeConfigurations."{profile}".config.{path}'
        result = subprocess.run(
            [
                "nix",
                "eval",
                "--json",
                target,
                "--apply",
                f'value: builtins.hasAttr "{name}" value',
            ],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(result.stdout)

    def evaluate(self, profile: str, path: str, function: str) -> object:
        target = f'.#homeConfigurations."{profile}".config.{path}'
        result = subprocess.run(
            ["nix", "eval", "--json", target, "--apply", function],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(result.stdout)

    def package_names(self, profile: str) -> set[str]:
        target = f'.#homeConfigurations."{profile}".config.home.packages'
        result = subprocess.run(
            ["nix", "eval", "--json", target, "--apply", "ps: map (p: p.pname or p.name) ps"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return set(json.loads(result.stdout))

    def test_kubernetes_tools_belong_to_the_mac(self) -> None:
        tools = {"kubectl", "mongosh"}

        with self.subTest(profile="mac"):
            self.assertLessEqual(tools, self.package_names("mac"))
            self.assertTrue(self.config_has("mac", "programs.zsh.shellAliases", "kgp"))

        with self.subTest(profile="wsl"):
            self.assertFalse(tools & self.package_names("wsl"))
            self.assertFalse(self.config_has("wsl", "programs.zsh.shellAliases", "kgp"))

    def test_workstations_have_rtk_for_the_claude_hook(self) -> None:
        for profile in ("mac", "wsl"):
            with self.subTest(profile=profile):
                self.assertIn("rtk", self.package_names(profile))

    def test_server_has_only_the_shell_tools(self) -> None:
        packages = self.package_names("vps")
        wanted = {"zsh", "starship", "fzf", "zoxide", "eza", "bat", "fd", "ripgrep", "helix", "home-manager"}
        unwanted = {
            "git", "gh", "mise", "direnv", "nushell", "yazi", "ffmpeg", "rtk", "glow", "tmux",
            "nil", "gopls", "taplo", "marksman", "bash-language-server", "typescript-language-server",
            "vscode-langservers-extracted", "nixfmt", "shfmt", "prettier", "kubectl",
        }

        self.assertEqual(wanted - packages, set())
        self.assertEqual(unwanted & packages, set())
        self.assertEqual([name for name in packages if name.startswith("nerd-fonts")], [])

    def test_server_writes_no_bash_or_git_files(self) -> None:
        files = self.evaluate(
            "vps",
            "home.file",
            "files: map (file: file.target) (builtins.filter (file: file.enable) (builtins.attrValues files))",
        )

        self.assertEqual(
            set(files),
            {
                ".cache/.keep",
                ".local/state/.keep",
                ".config/helix/config.toml",
                ".config/starship.toml",
                ".config/zsh/.zprofile",
                ".config/zsh/.zshenv",
                ".config/zsh/.zshrc",
                ".zshenv",
            },
        )
        self.assertFalse(self.evaluate("vps", "programs.bash.enable", "enable: enable"))

    def test_server_has_only_the_aliases_it_can_run(self) -> None:
        aliases = self.evaluate("vps", "programs.zsh.shellAliases", "aliases: aliases")

        self.assertEqual(set(aliases), {"cat", "ls", "ll", "tree", "st", "dif"})

    def test_server_leaves_user_services_alone(self) -> None:
        self.assertFalse(self.config_has("vps", "home.activation", "reloadSystemd"))

    def test_macos_defaults_belong_to_darwin_profiles(self) -> None:
        expected = {
            "NSGlobalDomain": {"AppleInterfaceStyle": "Dark", "_HIHideMenuBar": False},
            "com.apple.dock": {
                "autohide": True,
                "contents-immutable": True,
                "mru-spaces": False,
                "show-recents": False,
                "persistent-apps": [
                    {
                        "tile-type": "file-tile",
                        "tile-data": {
                            "file-data": {
                                "_CFURLString": f"/Applications/{app}.app/",
                                "_CFURLStringType": 0,
                            }
                        },
                    }
                    for app in (
                        "Dia",
                        "Rex",
                        "Zed",
                        "Slack",
                        "LarkSuite",
                        "WhatsApp",
                        "Telegram",
                        "Obsidian",
                        "Claude Duet",
                    )
                ],
            },
            "com.apple.menuextra.clock": {"ShowDate": 1, "ShowDayOfWeek": True},
        }

        for profile in ("mac", "wsl"):
            with self.subTest(profile=profile):
                result = subprocess.run(
                    ["nix", "eval", "--json", f'.#homeConfigurations."{profile}".config.targets.darwin.defaults'],
                    cwd=ROOT,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                set_values = {
                    domain: {key: value for key, value in keys.items() if value is not None}
                    for domain, keys in json.loads(result.stdout).items()
                }
                defaults = {domain: keys for domain, keys in set_values.items() if keys}
                self.assertEqual(defaults, {} if profile == "wsl" else expected)

    def test_org_go_variables_belong_only_to_the_mac(self) -> None:
        for profile, expected in (("mac", True), ("wsl", False)):
            for name in ("GOPRIVATE", "GONOSUMDB"):
                with self.subTest(profile=profile, name=name):
                    self.assertEqual(
                        self.config_has(profile, "home.sessionVariables", name), expected
                    )

    def test_skhd_belongs_to_darwin_profiles(self) -> None:
        boundaries = (
            ("launchd.agents", "skhd"),
            ("launchd.agents", "caps-lock-control"),
            ("home.activation", "reloadSkhd"),
            ("home.file", ".skhdrc"),
        )

        for profile in ("mac",):
            for path, name in boundaries:
                with self.subTest(profile=profile, path=path, name=name):
                    self.assertTrue(self.config_has(profile, path, name))

        for path, name in boundaries:
            with self.subTest(profile="wsl", path=path, name=name):
                self.assertFalse(self.config_has("wsl", path, name))

    def test_ghostty_live_link_belongs_to_darwin_profiles(self) -> None:
        for profile in ("mac",):
            with self.subTest(profile=profile):
                self.assertTrue(self.config_has(profile, "home.file", ".config/ghostty/config"))

        with self.subTest(profile="wsl"):
            self.assertFalse(
                self.config_has("wsl", "home.file", ".config/ghostty/config")
            )

    def test_workstations_link_the_shared_zed_settings(self) -> None:
        for profile in ("mac", "wsl"):
            with self.subTest(profile=profile):
                self.assertTrue(
                    self.config_has(profile, "homie.liveFiles", ".config/zed/settings.json")
                )
                self.assertFalse(self.config_has(profile, "home.activation", "seedZed"))

    def test_bootstrap_installs_runtimes_with_the_mise_of_the_profile(self) -> None:
        for profile, system in (("mac", "aarch64-darwin"), ("wsl", "x86_64-linux")):
            with self.subTest(profile=profile):
                package = nix_raw(f'homeConfigurations."{profile}".config.programs.mise.package')
                self.assertEqual(nix_raw(f"apps.{system}.mise.program"), f"{package}/bin/mise")
                self.assertNotEqual(package, nix_raw(f'homeConfigurations."{profile}".pkgs.mise'))


if __name__ == "__main__":
    unittest.main()

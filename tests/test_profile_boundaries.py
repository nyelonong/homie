import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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

    def test_kubernetes_tools_belong_to_personal(self) -> None:
        tools = {"kubectl", "mongosh"}

        with self.subTest(profile="zaki"):
            self.assertLessEqual(tools, self.package_names("zaki"))
            self.assertTrue(self.config_has("zaki", "programs.zsh.shellAliases", "kgp"))

        with self.subTest(profile="zaki@windows"):
            self.assertFalse(tools & self.package_names("zaki@windows"))
            self.assertFalse(self.config_has("zaki@windows", "programs.zsh.shellAliases", "kgp"))

    def test_every_profile_has_rtk_for_the_claude_hook(self) -> None:
        for profile in ("zaki", "zaki@windows"):
            with self.subTest(profile=profile):
                self.assertIn("rtk", self.package_names(profile))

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

        for profile in ("zaki", "zaki@windows"):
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
                self.assertEqual(defaults, {} if profile == "zaki@windows" else expected)

    def test_org_go_variables_belong_only_to_the_mac(self) -> None:
        for profile, expected in (("zaki", True), ("zaki@windows", False)):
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

        for profile in ("zaki",):
            for path, name in boundaries:
                with self.subTest(profile=profile, path=path, name=name):
                    self.assertTrue(self.config_has(profile, path, name))

        for path, name in boundaries:
            with self.subTest(profile="zaki@windows", path=path, name=name):
                self.assertFalse(self.config_has("zaki@windows", path, name))

    def test_ghostty_live_link_belongs_to_darwin_profiles(self) -> None:
        for profile in ("zaki",):
            with self.subTest(profile=profile):
                self.assertTrue(self.config_has(profile, "home.file", ".config/ghostty/config"))

        with self.subTest(profile="zaki@windows"):
            self.assertFalse(
                self.config_has("zaki@windows", "home.file", ".config/ghostty/config")
            )

    def test_omniwm_live_link_belongs_to_darwin_profiles(self) -> None:
        for profile in ("zaki",):
            with self.subTest(profile=profile):
                self.assertTrue(
                    self.config_has(profile, "home.file", ".config/omniwm/settings.toml")
                )

        with self.subTest(profile="zaki@windows"):
            self.assertFalse(
                self.config_has("zaki@windows", "home.file", ".config/omniwm/settings.toml")
            )

    def test_every_profile_links_the_shared_zed_settings(self) -> None:
        for profile in ("zaki", "zaki@windows"):
            with self.subTest(profile=profile):
                self.assertTrue(
                    self.config_has(profile, "homie.liveFiles", ".config/zed/settings.json")
                )
                self.assertFalse(
                    self.config_has(profile, "homie.privateFiles", ".config/zed/settings.json")
                )
                self.assertFalse(self.config_has(profile, "home.activation", "seedZed"))


if __name__ == "__main__":
    unittest.main()

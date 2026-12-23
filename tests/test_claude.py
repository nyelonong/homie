import json
import os
import re
import stat
import subprocess
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STATUS_LINE = ROOT / "claude/statusline-command.sh"
SETUP = ROOT / "scripts/claude-setup.sh"
PLUGINS = (
    "gopls-lsp@claude-plugins-official",
    "typescript-lsp@claude-plugins-official",
    "swift-lsp@claude-plugins-official",
    "diagram-design@diagram-design",
)


def write_program(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class StatusLineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        saved = {name: os.environ.pop(name, None) for name in ("GALDR_PLAN", "SENPAI_HOME")}
        os.environ["SENPAI_HOME"] = "/nonexistent/senpai"

        def restore() -> None:
            for name, value in saved.items():
                os.environ.pop(name, None)
                if value is not None:
                    os.environ[name] = value

        cls.addClassCleanup(restore)

    def test_first_row_shows_model_usage_and_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".claude").mkdir()
            repo = Path(tmp) / "repo"
            subprocess.run(["git", "init", "-q", "-b", "feat/x", str(repo)], check=True)
            subprocess.run(
                ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com",
                 "commit", "-q", "--allow-empty", "-m", "seed"],
                check=True,
            )
            (repo / "a.txt").write_text("a", encoding="utf-8")
            tz = "Asia/Jakarta"

            def line1(data: dict) -> tuple[str, str]:
                result = subprocess.run(
                    [str(STATUS_LINE)],
                    input=json.dumps(data),
                    check=False,
                    env={**os.environ, "HOME": tmp, "TZ": tz},
                    text=True,
                    capture_output=True,
                )
                assert result.stderr == "", result.stderr
                raw = result.stdout.splitlines()[0]
                return raw, re.sub(r"\x1b\[[0-9;]*m", "", raw)

            now = int(time.time())
            five_at = now + 2 * 3600 + 48 * 60 + 30
            week_at = (now // 3600 + 3 * 24) * 3600
            week_local = datetime.fromtimestamp(week_at, ZoneInfo(tz))
            day = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][week_local.weekday()]
            week_label = f"↻{day} {week_local:%H:%M}"
            base = {
                "model": {"display_name": "Opus 5.5"},
                "effort": {"level": "medium"},
                "workspace": {"current_dir": str(repo)},
                "context_window": {"used_percentage": 41},
                "rate_limits": {
                    "five_hour": {"used_percentage": 65, "resets_at": five_at},
                    "seven_day": {"used_percentage": 26, "resets_at": week_at},
                },
            }
            raw, plain = line1(base)
            assert plain == (
                "Opus 5.5 medium · ctx ▰▰▱▱▱ 41% · 5h ▰▰▰▱▱ 65% ↻2h48m · "
                f"7d ▰▱▱▱▱ 26% {week_label} · ▸ repo ⎇ feat/x *1"
            ), plain
            assert raw.startswith("\x1b[36mOpus 5.5 medium\x1b[0m"), repr(raw)
            assert "ctx \x1b[32m▰▰▱▱▱ 41%\x1b[0m" in raw, repr(raw)
            assert "5h \x1b[33m▰▰▰▱▱ 65%\x1b[0m" in raw, repr(raw)
            assert "7d \x1b[32m▰▱▱▱▱ 26%\x1b[0m" in raw, repr(raw)
            assert "\x1b[2m · \x1b[0m" in raw, repr(raw)
            assert "\x1b[1m▸ repo\x1b[0m \x1b[33m⎇ feat/x *1\x1b[0m" in raw, repr(raw)

            sub = repo / "internal" / "handler"
            sub.mkdir(parents=True)
            _, plain = line1({**base, "workspace": {"current_dir": str(sub)}})
            assert plain.endswith(" · ▸ repo / internal/handler ⎇ feat/x *1"), plain
            _, plain = line1({k: v for k, v in base.items() if k != "workspace"} | {"cwd": str(sub)})
            assert plain.endswith(" · ▸ repo / internal/handler ⎇ feat/x *1"), plain
            deep = repo / "a" / "very" / "long" / "path" / "that" / "goes" / "deeper"
            deep.mkdir(parents=True)
            tail = "a/very/long/path/that/goes/deeper"[-29:]
            _, plain = line1({**base, "workspace": {"current_dir": str(deep)}})
            assert plain.endswith(f" · ▸ repo / …{tail} ⎇ feat/x *1"), plain
            outside = Path(tmp) / "outside" / "dir"
            outside.mkdir(parents=True)
            raw, plain = line1({**base, "workspace": {"current_dir": str(outside)}})
            assert plain.endswith(" · ▸ ~/outside/dir"), plain
            assert raw.endswith("\x1b[1m▸ ~/outside/dir\x1b[0m"), repr(raw)

            edge = {**base, "context_window": {"used_percentage": 0}, "rate_limits": {
                "five_hour": {"used_percentage": 100, "resets_at": now + 5 * 60 + 30},
                "seven_day": {"used_percentage": 80, "resets_at": now + 8 * 24 * 3600},
            }}
            raw, plain = line1(edge)
            assert "ctx ▱▱▱▱▱ 0% · 5h ▰▰▰▰▰ 100% ↻5m · 7d ▰▰▰▰▱ 80% · ▸ repo ⎇" in plain, plain
            assert "ctx \x1b[32m▱▱▱▱▱ 0%\x1b[0m" in raw, repr(raw)
            assert "5h \x1b[31m▰▰▰▰▰ 100%\x1b[0m" in raw, repr(raw)
            assert "7d \x1b[31m▰▰▰▰▱ 80%\x1b[0m" in raw, repr(raw)

            raw, plain = line1({**base, "context_window": {"used_percentage": 49.6}})
            assert "ctx ▰▰▰▱▱ 50%" in plain and "ctx \x1b[33m" in raw, repr(raw)
            raw, plain = line1({**base, "context_window": {"used_percentage": 79}})
            assert "ctx ▰▰▰▰▱ 79%" in plain and "ctx \x1b[33m" in raw, repr(raw)

            _, plain = line1({k: v for k, v in base.items() if k != "rate_limits"})
            assert plain == "Opus 5.5 medium · ctx ▰▰▱▱▱ 41% · ▸ repo ⎇ feat/x *1", plain
            _, plain = line1({k: v for k, v in base.items() if k != "context_window"})
            assert plain.startswith("Opus 5.5 medium · 5h ▰▰▰▱▱ 65% ↻2h48m · 7d"), plain
            _, plain = line1({**base, "rate_limits": {"seven_day": {"used_percentage": 26}}})
            assert plain == "Opus 5.5 medium · ctx ▰▰▱▱▱ 41% · 7d ▰▱▱▱▱ 26% · ▸ repo ⎇ feat/x *1", plain
            _, plain = line1({"model": {"display_name": "Opus 5.5"}, "workspace": {"current_dir": ""}})
            assert plain == "Opus 5.5", plain

    def test_last_row_shows_the_galdr_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fake_bin = root / "bin"
            fake_bin.mkdir()
            galdr_bin = fake_bin / "galdr"
            galdr_args = root / "galdr-args"
            galdr_bin.write_text(
                "#!/bin/sh\n"
                f"echo \"$@\" > '{galdr_args}'\n"
                "[ \"$GALDR_FAIL\" = silent ] && exit 1\n"
                "[ -n \"$GALDR_FAIL\" ] && { echo boom >&2; echo partial; exit 1; }\n"
                "printf '%s\\n' \"$GALDR_JSON\"\n",
                encoding="utf-8",
            )
            galdr_bin.chmod(galdr_bin.stat().st_mode | stat.S_IXUSR)
            repo = root / "repo"
            (repo / "sub").mkdir(parents=True)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            bare = root / "bare"
            bare.mkdir()
            plan = {
                "title": "Plan title",
                "language": "id",
                "status": "in-progress",
                "done": 17,
                "total": 20,
                "phase": {"id": 2, "done": 7, "total": 8},
                "phases": 4,
                "current": {"id": 15, "status": "doing", "do": "A/B test go-engineering (D11)", "short": "A/B test go-engineering"},
                "open": 0,
                "parked": 7,
            }

            def render(cwd: Path, data: dict | None = None, **env: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [str(STATUS_LINE)],
                    input='{"session_id":"s/1","model":{"display_name":"Claude Test"},"workspace":{"current_dir":"%s"}}' % cwd,
                    check=False,
                    env={
                        **os.environ,
                        "HOME": tmp,
                        "PATH": f"{fake_bin}:{os.environ['PATH']}",
                        "GALDR_JSON": json.dumps(plan if data is None else data),
                        **env,
                    },
                    text=True,
                    capture_output=True,
                )

            def galdr_row(result: subprocess.CompletedProcess[str]) -> str | None:
                assert result.stderr == "", result.stderr
                rows = [re.sub(r"\x1b\[[0-9;]*m", "", row) for row in result.stdout.splitlines()]
                rows = [row for row in rows if "▰" in row or "▱" in row]
                assert len(rows) <= 1, rows
                return rows[0] if rows else None

            with_plan = render(repo / "sub")
            assert galdr_args.read_text(encoding="utf-8").split() == ["status", "--json", "--root", str(repo), "--session", "s_1"]
            assert galdr_row(with_plan) == "▰▰▰▰▰▰▰▰▱▱ 17/20 · phase 2/4 (7/8) · ▶ #15 A/B test go-engineering · ⏸ 7 parked", with_plan.stdout
            assert "galdr:" not in with_plan.stdout and "Plan title" not in with_plan.stdout, with_plan.stdout
            assert "\x1b[32m▰▰▰▰▰▰▰▰▱▱\x1b[0m" in with_plan.stdout, with_plan.stdout
            assert "\x1b[1;36m▶ #15 A/B test go-engineering\x1b[0m" in with_plan.stdout, with_plan.stdout
            assert "\x1b[2m⏸ 7 parked\x1b[0m" in with_plan.stdout, with_plan.stdout
            english = render(repo / "sub", {**plan, "language": "en", "open": 2, "parked": 0})
            assert galdr_row(english) == "▰▰▰▰▰▰▰▰▱▱ 17/20 · phase 2/4 (7/8) · ▶ #15 A/B test go-engineering · ● 2 open", english.stdout
            assert "\x1b[33m● 2 open\x1b[0m" in english.stdout, english.stdout
            no_total = render(repo / "sub", {**plan, "phases": 0})
            assert galdr_row(no_total) == "▰▰▰▰▰▰▰▰▱▱ 17/20 · phase 2 7/8 · ▶ #15 A/B test go-engineering · ⏸ 7 parked", no_total.stdout
            old_galdr = render(repo / "sub", {k: v for k, v in plan.items() if k != "phases"})
            assert galdr_row(old_galdr) == "▰▰▰▰▰▰▰▰▱▱ 17/20 · phase 2 7/8 · ▶ #15 A/B test go-engineering · ⏸ 7 parked", old_galdr.stdout
            done = render(repo / "sub", {**plan, "done": 20, "phase": None, "current": None, "parked": 0})
            assert galdr_row(done) == "▰▰▰▰▰▰▰▰▰▰ 20/20 · ✓ all done", done.stdout
            for status, row, color in (("waiting", "◐ #15 Ship it", "33"), ("blocked", "◐ #15 Ship it", "33"), ("done", "✓ #15 Ship it", "32")):
                shown = render(repo, {**plan, "phase": None, "parked": 0, "current": {"id": 15, "status": status, "short": "Ship it"}})
                assert galdr_row(shown) == f"▰▰▰▰▰▰▰▰▱▱ 17/20 · {row}", shown.stdout
                assert f"\x1b[{color}m{row}\x1b[0m" in shown.stdout, shown.stdout
            empty_work = render(repo, {**plan, "phase": None, "current": None, "parked": 0, "done": 0, "total": 0})
            assert galdr_row(empty_work) == "▱▱▱▱▱▱▱▱▱▱ 0/0 · no open task", empty_work.stdout
            later = render(repo, {**plan, "phase": None, "current": None, "parked": 3})
            assert galdr_row(later) == "▰▰▰▰▰▰▰▰▱▱ 17/20 · no open task · ⏸ 3 parked", later.stdout
            no_phase = render(repo / "sub", {**plan, "phase": None, "done": 0, "parked": 0})
            assert galdr_row(no_phase) == "▱▱▱▱▱▱▱▱▱▱ 0/20 · ▶ #15 A/B test go-engineering", no_phase.stdout
            long_task = render(repo / "sub", {**plan, "current": {**plan["current"], "short": "x" * 300}})
            assert len(galdr_row(long_task) or "") <= 100, long_task.stdout
            failing = render(repo / "sub", GALDR_FAIL="1")
            assert "partial" not in failing.stdout and failing.stderr == "", failing
            assert galdr_row(failing) is None and failing.stdout.endswith("\x1b[31mgaldr status failed: boom\x1b[0m\n"), failing.stdout
            silent = render(repo / "sub", GALDR_FAIL="silent")
            assert silent.stdout.endswith("\x1b[31mgaldr status failed\x1b[0m\n"), silent.stdout
            broken = render(repo / "sub", GALDR_JSON="not json")
            assert galdr_row(broken) is None and "not json" not in broken.stdout, broken.stdout
            empty = render(repo / "sub", GALDR_JSON="")
            assert galdr_row(empty) is None and empty.stdout.count("\n") == 1, empty.stdout
            assert galdr_row(render(bare)) is not None
            assert galdr_args.read_text(encoding="utf-8").split() == ["status", "--json", "--root", str(bare), "--session", "s_1"]


class SetupTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.log = self.root / "calls.log"
        self.settings = self.home / ".claude/settings.json"
        for name in ("jq", "bash"):
            found = subprocess.run(["which", name], check=True, capture_output=True, text=True).stdout.strip()
            self.bin.mkdir(exist_ok=True)
            (self.bin / name).symlink_to(found)
        write_program(self.bin / "rtk", 'echo "rtk $* ${CLAUDE_CONFIG_DIR:-}" >>"$LOG"\nexit "${RTK_EXIT:-0}"\n')
        write_program(self.root / "galdr/install.sh", 'echo "galdr $*" >>"$LOG"\nexit "${GALDR_EXIT:-0}"\n')
        self.claude = (
            'echo "claude $*" >>"$LOG"\n'
            'case "$*" in\n'
            '  --version) exit "${VERSION_EXIT:-0}" ;;\n'
            '  "auth status") exit "${AUTH_EXIT:-0}" ;;\n'
            '  "plugin list") printf "%s\\n" "${INSTALLED:-}" ;;\n'
            '  "plugin marketplace add"*) cat >/dev/null; exit "${ADD_EXIT:-0}" ;;\n'
            '  "plugin install"*) cat >/dev/null; exit "${INSTALL_EXIT:-0}" ;;\n'
            "esac\n"
        )
        write_program(self.bin / "claude", self.claude)

    def setup(self, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/sh", str(SETUP)],
            env={
                "HOME": str(self.home),
                "PATH": f"{self.bin}:/usr/bin:/bin",
                "GALDR_DIR": str(self.root / "galdr"),
                "LOG": str(self.log),
                **env,
            },
            capture_output=True,
            text=True,
        )

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_a_new_machine_gets_rules_hook_status_line_and_plugins(self) -> None:
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("galdr install claude", self.calls())
        self.assertIn("rtk init -g --hook-only --auto-patch ", self.calls())
        for plugin in PLUGINS:
            install = self.calls().index(f"claude plugin install {plugin}")
            owner = {"claude-plugins-official": "anthropics", "diagram-design": "cathrynlavery"}
            marketplace = plugin.split("@")[1]
            add = f"claude plugin marketplace add {owner[marketplace]}/{marketplace}"
            self.assertEqual(self.calls().count(add), 1)
            self.assertLess(self.calls().index(add), install)
        status_line = json.loads(self.settings.read_text(encoding="utf-8"))["statusLine"]
        self.assertEqual(status_line, {"type": "command", "command": 'bash "$HOME/.claude/statusline-command.sh"'})

    def test_a_rerun_keeps_settings_and_installed_plugins(self) -> None:
        self.settings.parent.mkdir()
        before = '{"statusLine": {"type": "command", "command": "mine"}, "model": "opus"}\n'
        self.settings.write_text(before, encoding="utf-8")
        result = self.setup(INSTALLED="\n".join(PLUGINS))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), before)
        self.assertFalse([call for call in self.calls() if "plugin install" in call or "marketplace add" in call])

    def test_other_settings_survive_the_new_status_line(self) -> None:
        self.settings.parent.mkdir()
        self.settings.write_text('{"model": "opus"}', encoding="utf-8")
        self.assertEqual(self.setup().returncode, 0)
        self.assertEqual(set(json.loads(self.settings.read_text(encoding="utf-8"))), {"model", "statusLine"})

    def test_broken_settings_stop_the_setup_unchanged(self) -> None:
        self.settings.parent.mkdir()
        self.settings.write_text("{broken", encoding="utf-8")
        self.assertNotEqual(self.setup().returncode, 0)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{broken")

    def test_missing_or_failing_galdr_stops_the_setup(self) -> None:
        self.assertNotEqual(self.setup(GALDR_EXIT="7").returncode, 0)
        (self.root / "galdr/install.sh").unlink()
        result = self.setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("galdr/install.sh", result.stderr)
        self.assertFalse(self.settings.exists())

    def test_plugins_wait_for_a_login(self) -> None:
        result = self.setup(AUTH_EXIT="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("make claude", result.stdout)
        self.assertFalse([call for call in self.calls() if "plugin" in call])

    def test_a_failed_step_stops_the_setup(self) -> None:
        for step in ("RTK_EXIT", "VERSION_EXIT", "ADD_EXIT", "INSTALL_EXIT"):
            with self.subTest(step=step):
                self.assertNotEqual(self.setup(**{step: "1"}).returncode, 0)

    def test_another_config_folder_does_not_split_the_setup(self) -> None:
        self.assertEqual(self.setup(CLAUDE_CONFIG_DIR=str(self.home / ".claude-personal")).returncode, 0)
        self.assertIn("rtk init -g --hook-only --auto-patch ", self.calls())
        self.assertTrue(self.settings.exists())

    def test_linked_settings_stay_linked(self) -> None:
        shared = self.root / "shared.json"
        shared.write_text('{"model": "opus"}', encoding="utf-8")
        self.settings.parent.mkdir()
        self.settings.symlink_to(shared)
        self.assertEqual(self.setup().returncode, 0)
        self.assertTrue(self.settings.is_symlink())
        self.assertIn("statusLine", json.loads(shared.read_text(encoding="utf-8")))
        self.assertEqual({path.name for path in self.root.glob("shared*")}, {"shared.json"})

    def test_claude_comes_from_its_own_installer(self) -> None:
        (self.bin / "claude").unlink()
        installed = self.home / ".local/bin/claude"
        write_program(
            self.bin / "curl",
            'echo "curl $*" >>"$LOG"\n'
            f"echo 'mkdir -p {installed.parent} && cp {self.root}/claude-program {installed}'\n",
        )
        write_program(self.root / "claude-program", self.claude)
        result = self.setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any(call.endswith("https://claude.ai/install.sh") for call in self.calls()))
        self.assertIn("claude auth status", self.calls())

    def test_a_failed_download_stops_the_setup(self) -> None:
        (self.bin / "claude").unlink()
        write_program(self.bin / "curl", "exit 22\n")
        self.assertNotEqual(self.setup().returncode, 0)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()

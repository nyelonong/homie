#!/usr/bin/env python3
"""Read-only health check for the macOS keyboard stack, live config links, and the checkout."""

from pathlib import Path
import os
import re
import subprocess
import sys

import gui_settings


REPO_ROOT = Path(__file__).resolve().parent.parent
CAPS_LOCK = 0x700000039
RIGHT_CONTROL = 0x7000000E4
SKHD_LABEL = "org.nix-community.home.skhd"
CAPS_LOCK_LABEL = "org.nix-community.home.caps-lock-control"
# Live files linked into the checkout (homie.liveFiles), as path below $HOME -> path in the repo.
LIVE_FILES = (
    (".claude/statusline-command.sh", "claude/statusline-command.sh"),
    (".config/starship.toml", "config/starship.toml"),
    (".config/helix/config.toml", "config/helix/config.toml"),
    (".config/helix/languages.toml", "config/helix/languages.toml"),
    (".config/gh/config.yml", "config/gh/config.yml"),
    (".config/git/ignore", "config/git/ignore"),
    (".config/glow/glow.yml", "config/glow/glow.yml"),
    (".config/zed/keymap.json", "config/zed/keymap.json"),
    (".config/agy/statusline.sh", "config/agy/statusline.sh"),
    (".config/terminal-browser/settings.json", "config/terminal-browser/settings.json"),
    (".config/ghostty/config", "config/ghostty/config"),
    (".skhdrc", ".skhdrc"),
)
MAX_NAMES = 5
ZED_SETTINGS = (".config/zed/settings.json", "apps/zed/settings.json")


def run(*command: str) -> str:
    try:
        result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout


def secure_input_pid(ioreg_output: str) -> int | None:
    match = re.search(r'"kCGSSessionSecureInputPID"\s*=\s*(\d+)', ioreg_output)
    return int(match.group(1)) if match else None


def caps_lock_remapped(hidutil_output: str) -> bool:
    for block in re.findall(r"\{[^}]*\}", hidutil_output):
        source = re.search(r"HIDKeyboardModifierMappingSrc\s*=\s*(\d+)", block)
        destination = re.search(r"HIDKeyboardModifierMappingDst\s*=\s*(\d+)", block)
        if source and destination and (int(source.group(1)), int(destination.group(1))) == (CAPS_LOCK, RIGHT_CONTROL):
            return True
    return False


def live_files(repo: Path) -> list[tuple[str, str]]:
    rex = sorted(path.name for path in (repo / "config/rex").glob("*") if path.is_file())
    return [*LIVE_FILES, ZED_SETTINGS, *((f".config/rex/{name}", f"config/rex/{name}") for name in rex)]


def linked_into(live: Path, source: Path) -> bool:
    return live.is_symlink() and live.resolve() == source.resolve()


def count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def check_checkout(repo: Path, runner=run) -> list[tuple[str, str, str]]:
    status = runner("git", "--no-optional-locks", "-C", str(repo), "status", "--porcelain", "--branch")
    if not status:
        unreadable = f"git could not read {repo}"
        return [("warn", "uncommitted", unreadable), ("warn", "unpushed", unreadable)]
    header, *changes = status.splitlines()

    if changes:
        names = [line[3:] for line in changes]
        more = f" and {len(names) - MAX_NAMES} more" if len(names) > MAX_NAMES else ""
        detail = f"{count(len(names), 'file')}: {', '.join(names[:MAX_NAMES])}{more}; commit them in {repo}"
        uncommitted = ("warn", "uncommitted", detail)
    else:
        uncommitted = ("ok", "uncommitted", "no uncommitted changes")

    ahead = re.search(r" \[ahead (\d+)", header)
    if "..." not in header or header.endswith(" [gone]"):
        unpushed = ("warn", "unpushed", "this branch has no upstream, so its commits may exist only here")
    elif ahead:
        unpushed = ("warn", "unpushed", f"{count(int(ahead.group(1)), 'commit')} not pushed; run: git push")
    else:
        unpushed = ("ok", "unpushed", "this branch is pushed")
    return [uncommitted, unpushed]


def check_gui_settings(home: Path, repo: Path) -> tuple[str, str, str]:
    name = "gui-settings"
    try:
        machine = gui_settings.Machine(repo, home)
        machine.stop_on_conflict()
        machine.stop_on_unrecorded()
    except (gui_settings.Problem, OSError, subprocess.TimeoutExpired) as error:
        return ("warn", name, str(error))
    waiting = machine.changes.in_repo
    if waiting:
        return ("warn", name, f"not applied to this Mac: {gui_settings.describe(waiting)}; quit that app, then make switch")
    private = machine.changes.private
    if private:
        return ("ok", name, f"kept on this Mac only, it holds a path or address: {gui_settings.describe(private)}")
    return ("ok", name, "this Mac and the repository agree")


def check_stack(home: Path, repo: Path, runner=run) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []

    def report(status: str, name: str, detail: str) -> None:
        results.append((status, name, detail))

    if re.search(r'"PID"\s*=\s*\d+', runner("launchctl", "list", SKHD_LABEL)):
        report("ok", "skhd", "running")
    else:
        report("fail", "skhd", f"not running; run: launchctl kickstart -k gui/{os.getuid()}/{SKHD_LABEL}")

    holder = secure_input_pid(runner("ioreg", "-l", "-w0"))
    if holder is None:
        report("ok", "secure-input", "not held")
    else:
        name = runner("ps", "-o", "comm=", "-p", str(holder)).strip() or "unknown process"
        report(
            "fail",
            "secure-input",
            f"held by pid {holder} ({name}); event taps are blocked. Close that app, or log out and back in",
        )

    if caps_lock_remapped(runner("hidutil", "property", "--get", "UserKeyMapping")):
        report("ok", "caps-remap", "Caps Lock is mapped to Right Control")
    else:
        report(
            "fail",
            "caps-remap",
            f"Caps Lock is not Right Control; run: launchctl kickstart gui/{os.getuid()}/{CAPS_LOCK_LABEL}",
        )

    # An app that saves by replacing the file breaks its link; its edits then sit outside the repo.
    broken = [target for target, source in live_files(repo) if not linked_into(home / target, repo / source)]
    if broken:
        report(
            "warn",
            "live-links",
            f"not linked into {repo}: {', '.join(broken)}; copy any edits into the repo "
            "(make zed-harvest for the Zed settings), then make switch",
        )
    else:
        report("ok", "live-links", "all live files link into the checkout")

    return results + check_checkout(repo, runner)


def main() -> int:
    results = check_stack(Path.home(), REPO_ROOT)
    if sys.platform == "darwin":
        results.append(check_gui_settings(Path.home(), REPO_ROOT))
    for status, name, detail in results:
        print(f"{status.upper():5} {name:14} {detail}")
    return 1 if any(status == "fail" for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())

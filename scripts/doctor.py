#!/usr/bin/env python3
"""Read-only health check for the macOS keyboard stack and live config links."""

from pathlib import Path
import os
import re
import subprocess
import sys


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
    (".config/zed/keymap.json", "config/zed/keymap.json"),
    (".config/ghostty/config", "config/ghostty/config"),
    (".skhdrc", ".skhdrc"),
)
ZED_SETTINGS = (".config/zed/settings.json", "apps/zed/settings.json")
# Files each profile links into the private checkout (homie.privateFiles); none today.
PRIVATE_FILES: dict[str, list[tuple[str, str]]] = {}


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


def live_files(repo: Path, profile: str = "zaki") -> list[tuple[str, str]]:
    rex = sorted(path.name for path in (repo / "config/rex").glob("*") if path.is_file())
    return [*LIVE_FILES, ZED_SETTINGS, *((f".config/rex/{name}", f"config/rex/{name}") for name in rex)]


def private_files(profile: str = "zaki") -> list[tuple[str, str]]:
    return PRIVATE_FILES.get(profile, [])


def linked_into(live: Path, source: Path) -> bool:
    return live.is_symlink() and live.resolve() == source.resolve()


def check_stack(
    home: Path, repo: Path, runner=run, profile: str = "zaki", private_repo: Path | None = None
) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []
    private_repo = private_repo or home / "homie-private"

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
    broken = [
        target for target, source in live_files(repo, profile) if not linked_into(home / target, repo / source)
    ]
    if broken:
        report(
            "warn",
            "live-links",
            f"not linked into {repo}: {', '.join(broken)}; copy any edits into the repo "
            "(make zed-harvest for the Zed settings), then make switch",
        )
    else:
        report("ok", "live-links", "all live files link into the checkout")

    private = private_files(profile)
    if private:
        broken = [
            target for target, source in private if not linked_into(home / target, private_repo / source)
        ]
        if not private_repo.is_dir():
            report("warn", "private-links", f"{private_repo} is missing; put the private config checkout there, then make switch")
        elif broken:
            report(
                "warn",
                "private-links",
                f"not linked into {private_repo}: {', '.join(broken)}; copy any edits there "
                f"(e.g. cp ~/{broken[0]} {private_repo}/{dict(private)[broken[0]]}), then make switch",
            )
        else:
            report("ok", "private-links", "private files link into the private checkout")

    return results


def main() -> int:
    profile = sys.argv[1] if len(sys.argv) > 1 else "zaki"
    results = check_stack(Path.home(), REPO_ROOT, profile=profile)
    for status, name, detail in results:
        print(f"{status.upper():5} {name:14} {detail}")
    return 1 if any(status == "fail" for status, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())

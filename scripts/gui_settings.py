#!/usr/bin/env python3
"""Keep chosen macOS preferences and apps/macos/settings.json in step, in both directions.

record  save changes made in an app to the repository, and commit that file
check   fail when a change made in an app is not in the repository yet
apply   write the values of the repository to this Mac
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple
from xml.parsers.expat import ExpatError
import argparse
import json
import os
import plistlib
import subprocess
import sys


SETTINGS = "apps/macos/settings.json"
GLOBAL = "NSGlobalDomain"
STYLE = "AppleInterfaceStyle"
AUTOMATIC = "AppleInterfaceStyleSwitchesAutomatically"
REX = "com.superlogical.rex"
MAX_NAMES = 5

Settings = dict[str, dict[str, object]]
Names = list[tuple[str, str]]


class Group(NamedTuple):
    """Every simple value whose name starts with the prefix is a setting, except window state."""

    prefix: str
    window_state: set[str]


GROUPS = {
    REX: Group(
        prefix="Workspace.",
        window_state={
            "Workspace.activityGroupingResetToPriority",
            "Workspace.launchKeyboardLayoutID",
            "Workspace.sidebarCollapsed",
            "Workspace.sidebarWidth",
        },
    ),
}
# A running app keeps its settings in memory and can write the old ones back.
OWNERS = {REX: "Rex"}
UNFINISHED = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply")


@dataclass
class Changes:
    same: Names = field(default_factory=list)
    in_app: Names = field(default_factory=list)
    in_repo: Names = field(default_factory=list)
    in_both: Names = field(default_factory=list)
    private: Names = field(default_factory=list)


class Problem(Exception):
    pass


def load(path: Path) -> Settings:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError as error:
        raise Problem(f"{path} is not valid JSON: {error}") from error


def save(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f".{path.name}.{os.getpid()}")
    draft.write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n")
    draft.replace(path)


def read_domain(domain: str) -> dict[str, object]:
    result = subprocess.run(["defaults", "export", domain, "-"], capture_output=True, timeout=10)
    if result.returncode != 0:
        raise Problem(f"cannot read the settings of {domain}: {result.stderr.decode(errors='replace').strip()}")
    try:
        values = plistlib.loads(result.stdout)
    except (ValueError, ExpatError) as error:
        raise Problem(f"cannot understand the settings of {domain}") from error
    return {key: value for key, value in values.items() if isinstance(value, (bool, int, float, str))}


def has_path_or_address(value: object) -> bool:
    return isinstance(value, str) and ("/" in value or "@" in value)


def read_live(repo: Settings) -> Settings:
    live: Settings = {}
    for domain in sorted({*repo, *GROUPS}):
        values = read_domain(domain)
        names = set(repo.get(domain, {}))
        if domain in GROUPS:
            group = GROUPS[domain]
            names |= {name for name in values if name.startswith(group.prefix)} - group.window_state
        live[domain] = {name: values.get(name) for name in sorted(names)}
        # In automatic mode macOS changes the style itself, so the style is not a choice of the user.
        if domain == GLOBAL and values.get(AUTOMATIC) and STYLE in names:
            live[domain][STYLE] = repo[domain][STYLE]
    return live


def find_changes(live: Settings, repo: Settings, base: Settings) -> Changes:
    """Compare with the base: the values on which this Mac and the repository last agreed."""
    changes = Changes()
    for domain, values in live.items():
        stored, known = repo.get(domain, {}), base.get(domain, {})
        for name, value in values.items():
            setting = (domain, name)
            if name in stored and stored[name] == value:
                changes.same.append(setting)
            elif has_path_or_address(value):
                changes.private.append(setting)
            elif name in known:
                app_changed = known[name] != value
                repo_changed = name in stored and known[name] != stored[name]
                if app_changed and repo_changed:
                    changes.in_both.append(setting)
                elif app_changed:
                    changes.in_app.append(setting)
                elif repo_changed:
                    changes.in_repo.append(setting)
            elif name not in stored:
                is_new_mac = not known
                if not is_new_mac:
                    changes.in_app.append(setting)
            elif known and domain in GROUPS and value is not None:
                changes.in_both.append(setting)
            else:
                changes.in_repo.append(setting)
    return changes


def describe(settings: Names) -> str:
    names = [f"{domain.rsplit('.', 1)[-1]} {name.removeprefix('Workspace.')}" for domain, name in settings]
    more = f" and {len(names) - MAX_NAMES} more" if len(names) > MAX_NAMES else ""
    return ", ".join(names[:MAX_NAMES]) + more


def is_running(app: str) -> bool:
    return subprocess.run(["pgrep", "-ax", app], capture_output=True).returncode == 0


def write_value(domain: str, name: str, value: object) -> None:
    if value is None:
        command = ["defaults", "delete", domain, name]
    elif isinstance(value, (bool, int, float, str)):
        # The -float option rounds to 32 bits; a property list keeps the exact value and type.
        command = ["defaults", "write", domain, name, plistlib.dumps(value).decode()]
    else:
        raise Problem(f"{domain} {name} has a value that is not a boolean, number, string or null")
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    if result.returncode != 0:
        raise Problem(f"cannot set {domain} {name}: {result.stderr.strip()}")


def git(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *arguments], capture_output=True, text=True, timeout=30)


def reason_not_to_commit(repo: Path) -> str:
    if git(repo, "symbolic-ref", "--short", "HEAD").stdout.strip() != "main":
        return "the checkout is not on main"
    git_dir = Path(git(repo, "rev-parse", "--absolute-git-dir").stdout.strip())
    if any((git_dir / name).exists() for name in UNFINISHED):
        return "a merge or rebase is not finished"
    if git(repo, "diff", "--cached", "--quiet").returncode != 0:
        return "other changes are staged"
    status = git(repo, "status", "--porcelain", "--", SETTINGS)
    if status.returncode != 0 or status.stdout:
        return f"{SETTINGS} has edits that are not committed"
    return ""


class Machine:
    def __init__(self, repo: Path, home: Path) -> None:
        self.repo = repo
        self.file = repo / SETTINGS
        self.base_file = home / ".local/state/homie/gui-settings.json"
        self.loaded = self.file.read_bytes() if self.file.exists() else b""
        self.stored = load(self.file)
        self.base = load(self.base_file)
        self.is_new = not self.base
        self.refresh()

    def refresh(self) -> None:
        self.live = read_live(self.stored)
        self.changes = find_changes(self.live, self.stored, self.base)

    def remember(self, settings: Names) -> None:
        before = json.dumps(self.base, sort_keys=True)
        for domain, name in settings:
            self.base.setdefault(domain, {})[name] = self.live[domain][name]
        if json.dumps(self.base, sort_keys=True) != before:
            save(self.base_file, self.base)

    def stop_on_conflict(self) -> None:
        if self.changes.in_both:
            raise Problem(
                f"changed both in the app and in {SETTINGS}: {describe(self.changes.in_both)}; "
                "set one of them to the value of the other, then run it again"
            )

    def stop_on_unrecorded(self) -> None:
        if self.changes.in_app:
            raise Problem(f"changed in an app and not recorded: {describe(self.changes.in_app)}; run: make record")

    def record(self) -> Names:
        """Save and commit together, or change nothing, so that the base never runs ahead of main."""
        changed = self.changes.in_app
        reason = reason_not_to_commit(self.repo)
        if not reason and self.file.read_bytes() != self.loaded:
            reason = f"{SETTINGS} changed while it was read"
        if reason and changed:
            raise Problem(f"not recorded, because {reason}: {describe(changed)}")
        if reason:
            return []
        if changed:
            for domain, name in changed:
                self.stored.setdefault(domain, {})[name] = self.live[domain][name]
            message = f"chore: record settings changed in apps ({describe(changed)})"
            try:
                save(self.file, self.stored)
                result = git(self.repo, "commit", "--quiet", "--message", message, "--", SETTINGS)
                if result.returncode != 0:
                    raise Problem(f"cannot commit {SETTINGS}: {(result.stderr or result.stdout).strip()}")
            except BaseException:
                self.file.write_bytes(self.loaded)
                raise
        self.remember(changed + self.changes.same)
        return changed

    def apply(self) -> tuple[Names, Names]:
        busy = {domain for domain, app in OWNERS.items() if is_running(app)}
        written = [setting for setting in self.changes.in_repo if setting[0] not in busy]
        for domain, name in written:
            write_value(domain, name, self.stored[domain][name])
        if (GLOBAL, AUTOMATIC) in written and STYLE in self.stored[GLOBAL]:
            style = self.stored[GLOBAL][STYLE]
            if read_domain(GLOBAL).get(STYLE) != style:
                write_value(GLOBAL, STYLE, style)
        self.refresh()
        waiting = [setting for setting in self.changes.in_repo if setting[0] in busy]
        lost = [setting for setting in self.changes.in_repo if setting[0] not in busy]
        unlisted = [
            (domain, name)
            for domain, values in self.live.items()
            for name in values
            if name not in self.stored.get(domain, {})
        ]
        self.remember(self.changes.same + waiting + unlisted)
        if lost:
            raise Problem(f"macOS did not keep: {describe(lost)}")
        return written, waiting


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("record", "check", "apply"))
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    options = parser.parse_args(arguments)

    try:
        machine = Machine(options.repo, Path.home())
        machine.stop_on_conflict()
        if options.action == "record" and machine.is_new:
            print("homie: nothing recorded before the first make switch on this Mac")
        elif options.action == "record":
            changed = machine.record()
            if changed:
                print(f"homie: recorded and committed {describe(changed)}")
            if machine.changes.private:
                print(f"homie: kept on this Mac only, it holds a path or address: {describe(machine.changes.private)}")
        else:
            machine.stop_on_unrecorded()
        if options.action == "apply":
            written, waiting = machine.apply()
            if written:
                print(f"homie: applied {describe(written)}")
            if waiting:
                print(
                    f"homie: not applied while Rex is open: {describe(waiting)}; "
                    "quit Rex, then run make switch in another terminal",
                    file=sys.stderr,
                )
    except (Problem, OSError, subprocess.TimeoutExpired) as error:
        print(f"homie: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

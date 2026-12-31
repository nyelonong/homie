# AGENTS.md

This file provides guidance to coding agents working in this repository.

## What this is

Personal dotfiles managed declaratively with a **Nix flake + Home Manager** for two active profiles: `mac` (personal mac, also used for work, aarch64-darwin) and `wsl` (WSL2, x86_64-linux). There is no application build; validation checks configuration and materializes the home environment.

## Commands

```bash
# Apply with the Home Manager version locked by this flake
make switch                     # PROFILE=mac default

# Install the GUI apps recorded in Brewfile (mac profile only)
make brew-bundle

# Read-only check of skhd, Secure Input, the Caps Lock remap, and live links
make doctor

# Live config links (Ghostty, Helix, Starship, Rex, skhd, Zed, Claude status line)
make test-live-config           # link targets, checkout path, first-switch adoption

# Claude Code: CLI, Galdr rules, rtk hook, status line, plugins
make claude

# Update locked inputs and apply
make update

# Repository gate
make fmt                        # format every Nix file; validate Zed settings
make check                      # secrets, app settings, formatting, shell, bootstrap, profile, and live-link checks

# Inspect outputs
nix flake show
```

Validation = `make check`, the relevant native activation package builds, `make switch` succeeds, and the resulting shell behaves.

## Architecture

The configuration has four layers:

1. **`flake.nix`** declares locked nixpkgs and Home Manager inputs, exposes the locked `home-manager` and `mise` apps for both supported systems, and defines the two active `homeConfigurations`. Each profile combines `(import ./home.nix)` with one module from `hosts/`.

2. **`home.nix`** is the ordered shared-module manifest, not a large option module:
   - **`modules/live-config.nix`** owns `homie.checkout` (default `~/homie`) and `homie.liveFiles`, which link files below `$HOME` straight into the checkout with `mkOutOfStoreSymlink`. Its `adoptLiveFiles` activation removes an old plain file only when it matches the checkout and otherwise stops the switch. It also owns `homie.privateCheckout` (default `~/homie-private`) and `homie.privateFiles` for work or sensitive files kept in a private checkout managed outside this repository. That checkout is never a flake input, so this one builds without it; a plain live file whose private copy is missing is moved into the private checkout once every file has passed.
   - **`modules/base.nix`** owns shared CLI packages, `GOPATH`/`GOBIN`, session PATH, fonts, XDG enablement, and shared live config files. Add CLI tools here. Add a `homie.liveFiles` entry when adding a file under `config/`.
   - **`modules/runtimes.nix`** owns direnv, mise integration, and global runtime pins.
   - **`modules/shell.nix`** owns shared Zsh aliases, zoxide, fzf, yazi, and Starship.
   - **`modules/skhd.nix`** owns skhd, `~/.skhdrc`, its launchd agent, the Caps Lock to Right Control remap, and reload activation for Darwin profiles.
   - **`modules/macos-defaults.nix`** owns macOS system defaults, including the locked Dock and its app list. The Dock reads them when it starts, so run `killall Dock` after a switch that changes them.
   - **`modules/laptop-check.nix`** owns the hourly macOS notification for high swap or low disk space.
   - **`modules/ghostty.nix`** owns the Ghostty live config link for Darwin profiles.
   - **`modules/zed.nix`** owns Zed's settings: a live link by default, a link into the private checkout where `homie.zed.settings = "private"`.
   - **`modules/claude.nix`** owns `rtk` and the Claude Code status line link; `scripts/claude-setup.sh` owns the rest of the Claude setup. Global Claude rules belong to `~/Projects/personal/galdr`.

3. **`hosts/`** contains active profile ownership:
   - `mac.nix` owns personal and work packages, kubectl and its aliases, Rex links, environment overrides, and the Cekat Go module scopes (this Mac is also the work machine).
   - `wsl.nix` owns WSL identity and home paths.
   Darwin-only behavior is gated by `pkgs.stdenv.hostPlatform.isDarwin`.

4. **Configuration sources are separated by writer ownership.** `config/` mirrors paths below `~/.config`; `.gitconfig` and `.skhdrc` mirror files directly below `$HOME`. Files in `config/` and `.skhdrc` are live links into the checkout, so app edits land in the repository without a switch. `.gitconfig` stays a read-only store file. `apps/zed/settings.json` is a live link on trial: Zed rewrites its own file, so its harvest target stays as the fallback and `make doctor` warns if a link was replaced. Every profile links the shared Zed settings; `make validate-zed` keeps `agent_servers.pi-acp` out of it.

`history/hosts/` contains inactive ByteDance and Tokopedia records. They preserve former-employer history and must not be imported into `flake.nix` or presented as supported profiles.

### Things worth knowing before editing

- **Three package sources coexist by design.** Nix owns CLI tools; mise owns language runtimes; Brew owns macOS GUI applications and anything not suited to Nix. Do not move language runtimes into `home.packages` or CLI tools into Brew.
- **`config/` follows target paths.** `config/starship.toml` is intentionally flat because its target is `~/.config/starship.toml`; Helix and Zed keymap use nested target directories. Settings the app rewrites itself, such as Zed, live under `apps/`.
- **Zed's shared settings must remain strict JSON without `agent_servers.pi-acp`.** `make validate-zed` checks `apps/zed/settings.json`; JSON comments and trailing commas are not supported.
- **New config needs an explicit `homie.liveFiles` mapping.** Nothing links all of `config/` at once, allowing profile-specific files. Rex is mapped per file in `hosts/mac.nix`. Keep `scripts/doctor.py`'s `LIVE_FILES` in step.
- **Check how an app saves before linking it.** An app that writes in place keeps the link; one that writes a temporary file and renames it replaces the link with a plain file. Apps that rewrite their own settings go under `apps/<tool>/` with harvest as a fallback; if `make doctor` shows the link keeps breaking, turn that app back into a seed.
- **Machine-only additions have their own files.** `~/.zshrc.local` and `~/.config/rex/local.lua` load when they exist and stay outside this repository.
- **`make zed-harvest` copies Zed's settings back** when Zed has replaced its live link with a plain file.
- **`make claude` needs a Galdr checkout** at `~/Projects/personal/galdr` or at `GALDR_DIR`. Run it after `make switch`, which installs `rtk`.
- **Work or sensitive values never enter this public repository.** `make scan-secrets` finds credentials, but not private names or addresses. Put such files in the private checkout through `homie.privateFiles`, and keep `scripts/doctor.py`'s private list in step.
- **Runtime pins live in `modules/runtimes.nix`.** After changing one, run `make switch` and `mise install`. Projects may still override pins with `mise.toml` or `.tool-versions`.
- **mise is pinned in `packages/mise.nix`, not in `flake.lock`.** `make update` does not raise it. To raise it, change the version and both platform hashes, then run `make switch`.
- **`NIXPKGS_ALLOW_UNFREE=1`**, `GOPATH`, `GOBIN`, and the mise shim fallback live in `modules/base.nix`. The shim path is required by non-interactive shells, editors, hooks, and launchd.
- **Shell aliases live in `modules/shell.nix`.** They depend on their corresponding packages in `modules/base.nix`.
- **Checks discover existing tracked and untracked Nix files.** Keep the `NIX_FILES` filter tolerant of deleted paths so formatting works during file moves.

## Adding a new machine

The public bootstrap entry point is:

```sh
curl -fsSL https://raw.githubusercontent.com/nyelonong/homie/main/bootstrap.sh | sh
```

It installs Nix when needed, clones or validates `~/homie`, requires the expected origin and a clean `main`, fetches and fast-forwards without rewriting history, generates an SSH key when absent, applies a platform-compatible profile through the locked Home Manager app, and installs pinned runtimes through the locked mise app.

`PROFILE` is set on `sh`, not `curl`:

```sh
curl -fsSL https://raw.githubusercontent.com/nyelonong/homie/main/bootstrap.sh | PROFILE=mac sh
```

Bootstrap supports macOS and WSL only. It rejects generic Linux, incompatible profiles, unexpected repositories, dirty worktrees, non-main branches, and non-fast-forward updates. Use `make switch` rather than bootstrap when intentionally testing local uncommitted configuration.

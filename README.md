<p align="center">
  <a href="flake.nix"><img src="https://img.shields.io/badge/Nix-flake-6e56cf?style=flat-square" alt="Nix flake"></a>
  <a href="https://github.com/nix-community/home-manager"><img src="https://img.shields.io/badge/home--manager-managed-22d3ee?style=flat-square" alt="home-manager managed"></a>
  <img src="https://img.shields.io/badge/platforms-macOS_·_WSL2-34d399?style=flat-square" alt="platforms macOS and WSL2">
  <img src="https://img.shields.io/badge/checks-format_·_profile_builds-64748b?style=flat-square" alt="format and profile build checks">
</p>

<h1 align="center">homie</h1>

<p align="center">
  <b>One command rebuilds my whole shell environment — packages, dotfiles, shell,<br>
  and pinned language runtimes — the same way on macOS and WSL2.</b>
</p>

<p align="center">
  <a href="#what-this-is">What</a> ·
  <a href="#how-it-fits-together">Architecture</a> ·
  <a href="#fresh-machine">Fresh machine</a> ·
  <a href="#daily-use">Daily use</a> ·
  <a href="#layout">Layout</a> ·
  <a href="#rules-of-the-house">Rules</a>
</p>

<p align="center">
  <i>Personal dotfiles as a <a href="flake.nix">Nix flake</a> + <a href="https://github.com/nix-community/home-manager">Home Manager</a> — shared modules in <code>modules/</code>, per-machine overrides in <code>hosts/</code>.</i>
</p>

---

## What this is

My machine setup, declarative and reproducible. Instead of shell scripts and
hand-installed tools that drift across machines, Nix owns CLI packages and dotfile
deployment while [mise](https://mise.jdx.dev) owns pinned language runtimes. `make switch`
materializes the selected Home Manager profile.

| Profile        | Machine      | System         |
| -------------- | ------------ | -------------- |
| `zaki`         | personal mac | aarch64-darwin |
| `zaki@cekat`   | work mac     | aarch64-darwin |
| `zaki@windows` | WSL2         | x86_64-linux   |

Former ByteDance and Tokopedia configuration fragments remain publicly available under
[`history/hosts/`](history/hosts/), but they are inactive records rather than supported profiles.

## How it fits together

```mermaid
flowchart LR
    L["modules/live-config.nix<br/>links into ~/homie"] --> H["home.nix<br/>shared module list"]
    B["modules/base.nix"] --> H
    R["modules/runtimes.nix"] --> H
    S["modules/shell.nix"] --> H
    K["modules/skhd.nix<br/>Darwin only"] --> H
    G["modules/ghostty.nix<br/>Darwin only"] --> H
    D["modules/herdr.nix<br/>Darwin only"] --> H
    A["modules/omniwm.nix<br/>Darwin only"] --> H
    Z["modules/zed.nix"] --> H
    M["modules/macos-defaults.nix<br/>Darwin only"] --> H
    H --> F["flake.nix"]
    HOST["hosts/*.nix<br/>active profile overrides"] --> F
    F --> OUT["homeConfigurations"]
```

`flake.nix` combines the shared module list from `home.nix` with one active host module.
The shared skhd, Ghostty, Herdr, OmniWM, and macOS defaults modules activate only for Darwin
profiles; profile-specific behavior stays in `hosts/`. The flake also exposes locked Home
Manager and mise apps used by bootstrap and the Make targets.

`config/` mirrors paths below `~/.config`. This is why `config/starship.toml` is
flat: Starship reads `~/.config/starship.toml`, while Helix and Zed keymap read files
inside their own directories. Files in `config/`, `.skhdrc`, and the app settings in `apps/`
are **live links**: the file in `~` points straight at the file in `~/homie`, so an edit made
in the app is already a change in this repository. `apps/` holds settings that the app
rewrites itself (OmniWM, Zed settings); their links are a trial, with harvest kept as the
fallback.

## Fresh machine

One command — no Git, Nix, or SSH key needed beforehand:

```sh
curl -fsSL https://raw.githubusercontent.com/nyelonong/homie/main/bootstrap.sh | sh
```

It installs Nix, clones this public repository to `~/homie`, generates an SSH key for
later pushes, applies the locked Home Manager configuration, and installs the pinned
language runtimes. On rerun, the checkout must be the expected repository on a clean
`main`; bootstrap fetches and fast-forwards it without discarding work or rewriting history.

`PROFILE` overrides the compatible OS default (`zaki` on macOS, `zaki@windows` on WSL2).
Set it on `sh`, not `curl`:

```sh
curl -fsSL https://raw.githubusercontent.com/nyelonong/homie/main/bootstrap.sh | PROFILE=zaki sh
```

Afterwards, restart the shell.

## Daily use

```sh
make switch    # apply config through the locked Home Manager (PROFILE=zaki default)
make update    # bump flake inputs, then apply
make fmt       # format every Nix file and validate app settings
make check     # run format, shell, bootstrap, profile-boundary, and app checks
make help      # list all targets
```

OmniWM rewrites its settings file on quit. Its live file links into `apps/omniwm/`, so GUI
changes land in the repository. After editing that file by hand, run `make omniwm-deploy`: it
stops OmniWM, puts your edits back after OmniWM writes its old state on quit, and restarts it.
If OmniWM ever replaces the link with a plain file, `make omniwm-harvest` copies it back.

### OmniWM workspaces and monitors

The settings keep workspaces 1–3 assigned to OmniWM's native `secondary` display and
workspaces 4–5 assigned to `main`, preserving the laptop-only fallback. Move the
active workspace between monitors with `cmd+alt+shift+arrow` (skhd → `omniwmctl
workspace move-to-monitor`); placement is manual and authoritative — there is no
runtime routing agent that could override it.

Zed's settings file links into `apps/zed/settings.json` on the personal Mac and WSL2. On the
Cekat Mac it links into the private checkout instead (`~/homie-private/zed/settings.json`,
`homie.zed.settings = "private"`), because its work-only settings must not reach this public
repository. `make validate-zed` rejects `agent_servers.pi-acp` in the shared file. If Zed
replaces the link with a plain file, harvest it back:

```sh
PROFILE=zaki make zed-harvest                          # personal Mac and WSL2
cp ~/.config/zed/settings.json ~/homie-private/zed/    # Cekat Mac
```

Harvest rejects `agent_servers.pi-acp` for every profile, and `zed-harvest` and `zed-deploy`
refuse the Cekat profile so its settings never touch the shared file.

### Live config links

Ghostty, Herdr, Helix, Starship, Rex, skhd, OmniWM, and Zed read files that link into
`~/homie` (Cekat's Zed settings link into `~/homie-private`). Edit them from the app or from `~` and the change shows up in `git diff`; no
`make switch` or harvest is needed. Reload the app as usual (Ghostty: `Cmd+Shift+,`).

`homie.checkout` (default `~/homie`) sets where the links point. On the first switch after
a file becomes a live link, an old plain file in its place is removed only if it already
matches the repository; otherwise the switch stops and names the file, so copy its edits
into the repository first. `make doctor` warns if an app later replaces a link with a plain
file.

### Private config (homie-private)

Work-only or sensitive files live in a second, private repository cloned to `~/homie-private`
(`homie.privateCheckout`), listed per host in `homie.privateFiles`. It is not a flake input:
this repository only names paths in it, so it still evaluates and builds in CI and for anyone
without access, and the private files stay live links like the public ones. Today it holds
one file:

```text
~/homie-private/
  zed/settings.json    Cekat Mac Zed settings (agent_servers.pi-acp and other work values)
```

On the Cekat Mac, clone it before switching:

```sh
git clone git@github.com:nyelonong/homie-private.git ~/homie-private
PROFILE=zaki@cekat make switch
```

If the private file does not exist yet, the switch moves the current plain
`~/.config/zed/settings.json` into `~/homie-private/zed/` and links it; commit it there. A
missing `~/homie-private` stops the switch with a message, and `make doctor` checks these
links as `private-links`.

## Layout

```text
flake.nix            locked inputs, apps, and active homeConfigurations
home.nix             ordered list of shared Home Manager modules
modules/live-config.nix  homie.checkout/liveFiles and homie.privateCheckout/privateFiles links
modules/base.nix     packages, paths, environment, fonts, shared live config files
modules/runtimes.nix mise and direnv configuration
modules/shell.nix    shared Zsh, aliases, and prompt configuration
modules/skhd.nix     shared Darwin skhd configuration and launchd lifecycle
modules/ghostty.nix  shared Darwin Ghostty live config link
modules/herdr.nix    shared Darwin Herdr package and live config link
modules/macos-defaults.nix  shared Darwin system defaults (dark mode, Dock, menu bar clock)
modules/omniwm.nix   shared Darwin OmniWM live settings link
modules/zed.nix      Zed settings: link into this repo, or into homie-private
hosts/               active per-machine identity, packages, and overrides
history/hosts/       inactive former-employer configuration records
config/              mirrors ~/.config as live links (starship, helix, Zed keymap,
                     Ghostty, Herdr, Rex)
apps/omniwm/         OmniWM settings (live link, app rewrites it)
apps/zed/            Zed settings (live link; Cekat links into homie-private)
scripts/, tests/     validation and behavior regressions
.gitconfig           → ~/.gitconfig
.skhdrc              → ~/.skhdrc (live link) for both Darwin profiles
bootstrap.sh         validated fresh-machine and rerun setup
```

## Rules of the house

- **Live config can be edited anywhere.** Files in `config/` and `.skhdrc` link into this
  checkout, so editing them in the app or in `~` edits the repository. `.gitconfig` is still a
  read-only store link and changes on `make switch`. Settings in `apps/` link too; their
  harvest targets are the fallback if an app replaces a link with a plain file. `~/.zshrc.local` is the ignored
  escape hatch for unshared machine-specific shell additions.
- **New CLI tools go in `modules/base.nix`, not Brew.** Language runtimes are the exception:
  mise owns their pins in `modules/runtimes.nix`, preserving per-project overrides through
  `mise.toml` or `.tool-versions`.
- **`config/` follows deployed XDG paths, not a folder-per-application convention.** Add a
  corresponding `homie.liveFiles` entry in `modules/base.nix` for each new managed file.
- **Brew owns macOS GUI applications and anything not suited to Nix.** Nix may still own
  their service or deployment configuration.
- **Apps that rewrite their own settings live in `apps/`, not `config/`.** They keep deploy and
  harvest targets in case saving replaces the link.

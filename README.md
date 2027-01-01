# homie

My machines, rebuilt with one command. A [Nix flake](flake.nix) and
[Home Manager](https://github.com/nix-community/home-manager) set up the shell, CLI tools,
dotfiles and macOS settings on a Mac and on WSL2, and a small shell setup on an Ubuntu server.

These dotfiles have been with me since 2024, through Tokopedia and ByteDance. What is left of
those setups is in [`history/hosts/`](history/hosts/).

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/nyelonong/homie/main/bootstrap.sh | sh
```

A new machine needs nothing else first. The script installs Nix, clones this repository to
`~/homie`, creates an SSH key if there is none, applies the profile and, except on `vps`,
installs the language runtimes. It is safe to run again: it never discards local work.

| Profile | Machine                                              |
| ------- | ---------------------------------------------------- |
| `mac`   | Mac (ARM)                                            |
| `wsl`   | WSL2 (x86)                                           |
| `vps`   | Ubuntu server (x86), only with `PROFILE=vps` on `sh` |

## Use

```sh
make switch    # apply the configuration
make update    # update the locked inputs, then apply
make check     # run every check
make doctor    # find what is broken on this Mac
make help      # list the rest
```

## Worth borrowing

- **Edits without a rebuild.** Config files in `~` link straight into this checkout, so a change
  made in an app shows up in `git diff`. A switch stops instead of overwriting a file that has
  unsaved edits. See [`modules/live-config.nix`](modules/live-config.nix).
- **Caps Lock plus a number opens an app**, even one in a fullscreen Space. See
  [`modules/skhd.nix`](modules/skhd.nix) and [`.skhdrc`](.skhdrc).
- **Settings changed in an app come back here.** An hourly check saves the chosen macOS and Rex
  settings to [`apps/macos/settings.json`](apps/macos/settings.json) and commits that file.
- **The Dock as code.** Its apps and their order are in
  [`modules/macos-defaults.nix`](modules/macos-defaults.nix).
- **A warning before the laptop slows down**, from an hourly check of swap and disk space. See
  [`modules/laptop-check.nix`](modules/laptop-check.nix).

To use it yourself, fork it, then change the user names in [`hosts/`](hosts/) and the
repository address in [`bootstrap.sh`](bootstrap.sh).

[`AGENTS.md`](AGENTS.md) explains the structure and the rules for changing it.

## License

[MIT](LICENSE)

{
  pkgs,
  config,
  lib,
  ...
}:
{
  home = {
    stateVersion = "26.05";

    packages = with pkgs; [
      # vcs (delta: git pager, wired in .gitconfig)
      git
      gh
      delta

      # lang / versioning (runtime versions: see programs.mise)
      nixfmt
      nil
      gopls
      shfmt
      taplo
      marksman
      bash-language-server
      typescript-language-server
      vscode-langservers-extracted
      prettier

      # cli tools
      eza
      # Only coreutils' timeout: the full package would shadow BSD ls/date/stat.
      (runCommand "coreutils-timeout" { } ''
        mkdir -p $out/bin
        ln -s ${coreutils}/bin/timeout $out/bin/timeout
      '')
      bat
      fd
      ripgrep
      jq
      jc
      miller
      nushell
      tealdeer
      tmux
      glow
      helix
      cmake
      ffmpeg

      # fonts
      pkgs.nerd-fonts.fira-code
      pkgs.nerd-fonts.droid-sans-mono
      pkgs.nerd-fonts.hack
    ];

    sessionVariables = {
      GOPATH = "${config.home.homeDirectory}/Projects/go";
      GOBIN = "${config.home.homeDirectory}/Projects/go/bin";

      NIXPKGS_ALLOW_UNFREE = "1";
    };

    sessionPath = [
      "${config.home.homeDirectory}/.cache/.bun/bin"
      "${config.home.homeDirectory}/Projects/go/bin"
      # Non-interactive shells do not receive mise's direct PATH activation.
      "${config.home.homeDirectory}/.local/share/mise/shims"
      "${config.home.homeDirectory}/.local/bin"
      "${config.home.homeDirectory}/.opencode/bin"
    ];

    file.".gitconfig".source = ../.gitconfig;
  };

  # Linked straight into the checkout: edits made in these apps land in ~/homie without a switch.
  homie.liveFiles = {
    ".config/starship.toml" = "config/starship.toml";
    ".config/helix/config.toml" = "config/helix/config.toml";
    ".config/helix/languages.toml" = "config/helix/languages.toml";
    ".config/zed/keymap.json" = "config/zed/keymap.json";
  };

  home.activation.seedZed = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    live="$HOME/.config/zed/settings.json"
    if [ -L "$live" ]; then
      rm "$live"
    fi
    if [ ! -f "$live" ]; then
      mkdir -p "$(dirname "$live")"
      install -m 0644 "${../apps/zed/settings.json}" "$live"
    fi
  '';

  xdg.enable = true;
  fonts.fontconfig.enable = true;
  programs.home-manager.enable = true;
}

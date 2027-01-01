{ pkgs, ... }:
{
  imports = [
    ../modules/live-config.nix
    ../modules/shell.nix
  ];

  home = {
    username = "ubuntu";
    homeDirectory = "/home/ubuntu";
    stateVersion = "26.05";

    packages = with pkgs; [
      eza
      bat
      fd
      ripgrep
      helix
    ];
  };

  homie.liveFiles = {
    ".config/starship.toml" = "config/starship.toml";
    ".config/helix/config.toml" = "config/helix/config.toml";
  };

  xdg.enable = true;
  programs.home-manager.enable = true;

  # This user also runs the services of the server; Home Manager must not add units or variables to them.
  systemd.user.enable = false;
}

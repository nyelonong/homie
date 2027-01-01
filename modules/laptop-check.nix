{
  config,
  pkgs,
  lib,
  ...
}:
let
  laptopCheck = pkgs.writeShellApplication {
    name = "laptop-check";
    text = builtins.readFile ../scripts/laptop-check.sh;
  };
in
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    home.packages = [ laptopCheck ];

    launchd.agents.laptop-check = {
      enable = true;
      config = {
        ProgramArguments = [ "${laptopCheck}/bin/laptop-check" ];
        # Homebrew owns terminal-notifier: macOS ties the notification permission to its app bundle.
        EnvironmentVariables.PATH = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:${config.home.profileDirectory}/bin";
        StartInterval = 3600;
        ProcessType = "Background";
      };
    };
  };
}

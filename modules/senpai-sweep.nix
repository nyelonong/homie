{
  config,
  pkgs,
  lib,
  ...
}:
let
  home = config.home.homeDirectory;
in
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    launchd.agents.senpai-sweep = {
      enable = true;
      config = {
        ProgramArguments = [
          "/usr/bin/python3"
          "${home}/Projects/personal/galdr/bin/sweep.py"
        ];
        EnvironmentVariables.PATH = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:${config.home.profileDirectory}/bin:${home}/.local/bin:${home}/.cargo/bin";
        StartCalendarInterval = [
          {
            Hour = 8;
            Minute = 15;
          }
        ];
        StandardErrorPath = "${home}/Library/Logs/senpai-sweep.log";
        ProcessType = "Background";
      };
    };
  };
}

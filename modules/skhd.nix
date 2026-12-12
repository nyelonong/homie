{ pkgs, lib, ... }:
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    homie.liveFiles.".skhdrc" = ".skhdrc";

    home = {
      packages = [ pkgs.skhd ];

      activation.reloadSkhd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        ${pkgs.skhd}/bin/skhd -r || true
      '';
    };

    launchd.agents.skhd = {
      enable = true;
      config = {
        ProgramArguments = [ "${pkgs.skhd}/bin/skhd" ];
        KeepAlive = true;
        RunAtLoad = true;
      };
    };
  };
}

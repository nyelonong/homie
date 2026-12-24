{ pkgs, lib, ... }:
let
  # hidutil usage IDs: 0x700000039 and 0x7000000E4; Nix has no hex literals.
  capsLock = 30064771129;
  rightControl = 30064771300;
in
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

    launchd.agents.caps-lock-control = {
      enable = true;
      config = {
        ProgramArguments = [
          "/usr/bin/hidutil"
          "property"
          "--set"
          (builtins.toJSON {
            UserKeyMapping = [
              {
                HIDKeyboardModifierMappingSrc = capsLock;
                HIDKeyboardModifierMappingDst = rightControl;
              }
            ];
          })
        ];
        RunAtLoad = true;
      };
    };
  };
}

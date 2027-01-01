{
  config,
  pkgs,
  lib,
  ...
}:
let
  guiSettings = pkgs.writeShellApplication {
    name = "gui-settings";
    runtimeInputs = [
      pkgs.git
      pkgs.python3
    ];
    text = ''
      PATH="$PATH:/usr/bin:/bin"
      exec python3 -B ${../scripts/gui_settings.py} "$@" --repo ${lib.escapeShellArg config.homie.checkout}
    '';
  };
  dockApps = [
    "Dia"
    "Rex"
    "Zed"
    "Slack"
    "LarkSuite"
    "WhatsApp"
    "Telegram"
    "Obsidian"
    "Claude Duet"
  ];
in
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    home.packages = [ guiSettings ];

    home.activation = {
      checkGuiSettings = lib.hm.dag.entryBefore [ "writeBoundary" ] ''
        ${lib.getExe guiSettings} check
      '';
      applyGuiSettings = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        run ${lib.getExe guiSettings} apply
      '';
    };

    targets.darwin.defaults."com.apple.dock".persistent-apps = map (app: {
      tile-type = "file-tile";
      tile-data.file-data = {
        _CFURLString = "/Applications/${app}.app/";
        _CFURLStringType = 0;
      };
    }) dockApps;

    # 18 shows the Bluetooth icon in the menu bar; 8 keeps it in Control Center only.
    targets.darwin.currentHostDefaults."com.apple.controlcenter".Bluetooth = 18;
  };
}

{ pkgs, lib, ... }:
let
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
    targets.darwin.defaults = {
      NSGlobalDomain = {
        AppleInterfaceStyle = "Dark";
        _HIHideMenuBar = false;
      };
      "com.apple.dock" = {
        autohide = true;
        contents-immutable = true;
        mru-spaces = false;
        show-recents = false;
        persistent-apps = map (app: {
          tile-type = "file-tile";
          tile-data.file-data = {
            _CFURLString = "/Applications/${app}.app/";
            _CFURLStringType = 0;
          };
        }) dockApps;
      };
      "com.apple.menuextra.clock" = {
        ShowDate = 1;
        ShowDayOfWeek = true;
      };
    };

    # 18 shows the Bluetooth icon in the menu bar; 8 keeps it in Control Center only.
    targets.darwin.currentHostDefaults."com.apple.controlcenter".Bluetooth = 18;
  };
}

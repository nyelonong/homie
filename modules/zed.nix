{ config, lib, ... }:
let
  cfg = config.homie.zed;
in
{
  options.homie.zed.linkSettings = lib.mkOption {
    type = lib.types.bool;
    default = true;
    description = ''
      Link Zed's settings.json into the checkout. Turn off where the live settings hold
      machine-only values (such as Cekat's agent_servers.pi-acp) that must not reach the
      public repository; the shared seed is then copied once and stays app-owned.
    '';
  };

  config = lib.mkMerge [
    (lib.mkIf cfg.linkSettings {
      # Trial: Zed may save by replacing the file; make doctor warns if the link breaks.
      homie.liveFiles.".config/zed/settings.json" = "apps/zed/settings.json";
    })

    (lib.mkIf (!cfg.linkSettings) {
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
    })
  ];
}

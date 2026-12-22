{ config, lib, ... }:
let
  cfg = config.homie.zed;
in
{
  options.homie.zed.settings = lib.mkOption {
    type = lib.types.enum [
      "public"
      "private"
    ];
    default = "public";
    description = ''
      Where Zed's settings.json links to. "public" uses apps/zed/settings.json in this
      repository; "private" uses zed/settings.json in homie.privateCheckout, for machines
      whose settings hold values (such as work-only agent_servers.pi-acp) that must stay out
      of the public repository.
    '';
  };

  # Trial: Zed may save by replacing the file; make doctor warns if the link breaks.
  config = lib.mkMerge [
    (lib.mkIf (cfg.settings == "public") {
      homie.liveFiles.".config/zed/settings.json" = "apps/zed/settings.json";
    })
    (lib.mkIf (cfg.settings == "private") {
      homie.privateFiles.".config/zed/settings.json" = "zed/settings.json";
    })
  ];
}

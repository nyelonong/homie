{ pkgs, lib, ... }:
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    home.packages = [ pkgs.herdr ];

    # Herdr writes settings in place (no rename), so the live file can link into the checkout.
    homie.liveFiles.".config/herdr/config.toml" = "config/herdr/config.toml";
  };
}

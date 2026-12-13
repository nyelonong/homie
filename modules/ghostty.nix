{ pkgs, lib, ... }:
{
  # Ghostty only reads its config, so the live file links straight into the checkout.
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    homie.liveFiles.".config/ghostty/config" = "config/ghostty/config";
  };
}

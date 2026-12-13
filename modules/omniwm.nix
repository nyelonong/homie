{ pkgs, lib, ... }:
{
  config = lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
    # Trial: OmniWM rewrites its settings on quit and may replace the file; make doctor warns if
    # the link breaks, and make omniwm-harvest copies a replaced file back into the repository.
    homie.liveFiles.".config/omniwm/settings.toml" = "apps/omniwm/settings.toml";
  };
}

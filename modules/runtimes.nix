{ pkgs, ... }:
{
  programs = {
    direnv = {
      enable = true;
      enableZshIntegration = true;
      nix-direnv.enable = true;
    };

    # mise owns runtime pins so projects can override them independently of Nix packages.
    mise = {
      enable = true;
      package = pkgs.callPackage ../packages/mise.nix { };
      enableZshIntegration = true;

      globalConfig = {
        settings.idiomatic_version_file_enable_tools = [ "node" ];
        tools = {
          go = "1.26.12";
          node = "26.15.1";
          pnpm = "11.29.1";
          python = "3.13.18";
          rust = "1.97.1";
          uv = "0.14.0";
          bun = "1.3.14";
        };
      };
    };
  };
}

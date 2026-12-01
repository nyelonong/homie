{
  description = "home sweet home";

  # inputs are other flakes you use within your own flake, dependencies
  # if you will
  inputs = {
    # unstable has the 'freshest' packages you will find, even the AUR
    # doesn't do as good as this, and it's all precompiled.
    nixpkgs.url = "github:nixos/nixpkgs/nixpkgs-unstable";
    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  # In this context, outputs are mostly about getting home-manager what it
  # needs since it will be the one using the flake
  outputs =
    { nixpkgs, home-manager, ... }:
    let
      supportedSystems = [
        "aarch64-darwin"
        "x86_64-linux"
      ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
      mkHome =
        system: extra:
        home-manager.lib.homeManagerConfiguration {
          pkgs = import nixpkgs {
            inherit system;
            config.allowUnfree = true;
          };
          modules = (import ./home.nix) ++ extra;
        };
    in
    {
      formatter = forAllSystems (system: nixpkgs.legacyPackages.${system}.nixfmt);

      apps = forAllSystems (system: {
        home-manager = {
          type = "app";
          program = "${home-manager.packages.${system}.home-manager}/bin/home-manager";
        };
        mise = {
          type = "app";
          program = "${nixpkgs.legacyPackages.${system}.mise}/bin/mise";
        };
      });

      homeConfigurations = {
        "zaki" = mkHome "aarch64-darwin" [
          ./hosts/personal.nix
          {
            programs.zsh.shellAliases.claude-personal = ''CLAUDE_CONFIG_DIR="$HOME/.claude-personal" command claude'';
          }
        ];
        "zaki@cekat" = mkHome "aarch64-darwin" [ ./hosts/cekat.nix ]; # work mac
        "zaki@windows" = mkHome "x86_64-linux" [ ./hosts/windows.nix ]; # WSL2 on Windows
      };
    };
}

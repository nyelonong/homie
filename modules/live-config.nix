{ config, lib, ... }:
let
  cfg = config.homie;

  # One shell-quoted adoption call per linked file, for the check below.
  calls =
    kind: checkout: files:
    lib.mapAttrsToList (
      target: source:
      "homie_adopt ${kind} ${lib.escapeShellArg target} ${lib.escapeShellArg "${checkout}/${source}"}"
    ) files;

  link =
    checkout: files:
    lib.mapAttrs (_: source: {
      source = config.lib.file.mkOutOfStoreSymlink "${checkout}/${source}";
    }) files;
in
{
  options.homie = {
    checkout = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/homie";
      defaultText = lib.literalExpression ''"''${config.home.homeDirectory}/homie"'';
      description = "Absolute path of the homie checkout that live config links point into.";
    };

    liveFiles = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      default = { };
      example = {
        ".config/starship.toml" = "config/starship.toml";
      };
      description = ''
        Files linked straight into the checkout instead of the Nix store, keyed by their
        path below $HOME. Edits made in the app land in the repository without a switch.
      '';
    };

    privateCheckout = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/homie-private";
      defaultText = lib.literalExpression ''"''${config.home.homeDirectory}/homie-private"'';
      description = ''
        Absolute path of a separate, private checkout for work or sensitive config. It is
        never a flake input: the public repository only names paths in it, so it still
        evaluates and builds where the private repository cannot be read.
      '';
    };

    privateFiles = lib.mkOption {
      type = lib.types.attrsOf lib.types.str;
      default = { };
      example = {
        ".config/zed/settings.json" = "zed/settings.json";
      };
      description = ''
        Like liveFiles, but linked into homie.privateCheckout. A plain live file whose
        private copy does not exist yet is moved into the private checkout on switch.
      '';
    };
  };

  config = lib.mkIf (cfg.liveFiles != { } || cfg.privateFiles != { }) {
    home.file = link cfg.checkout cfg.liveFiles // link cfg.privateCheckout cfg.privateFiles;

    # A live file that is still a plain file (an old seed or an app default) is removed only when
    # it already matches the checkout; otherwise the switch stops so no unsaved edit is lost.
    # Private files that only exist live are moved into the private checkout, but only once
    # every file has passed, so a stopped switch leaves the home directory as it was.
    home.activation.adoptLiveFiles = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
      homie_blocked=0
      homie_moves=()
      homie_adopt() {
        kind="$1"
        live="$HOME/$2"
        repo="$3"
        if [ "$kind" = private ] && [ ! -d ${lib.escapeShellArg cfg.privateCheckout} ]; then
          echo "homie: ${cfg.privateCheckout} is missing; put the private config checkout there or set homie.privateCheckout" >&2
          homie_blocked=1
        elif [ ! -f "$repo" ]; then
          if [ "$kind" = private ] && [ -f "$live" ] && [ ! -L "$live" ]; then
            homie_moves+=("$live" "$repo")
          elif [ "$kind" = private ]; then
            echo "homie: $repo is missing; add it to the private config checkout" >&2
            homie_blocked=1
          else
            echo "homie: $repo is missing; clone homie to ${cfg.checkout} or set homie.checkout" >&2
            homie_blocked=1
          fi
        elif [ -f "$live" ] && [ ! -L "$live" ]; then
          if cmp -s "$live" "$repo"; then
            rm "$live"
          else
            echo "homie: $live has edits that are not in $repo." >&2
            echo "homie: copy it there (cp \"$live\" \"$repo\"), or keep it aside" >&2
            echo "homie: (mv \"$live\" \"$live.homie-backup\"), then switch again." >&2
            homie_blocked=1
          fi
        fi
      }
      ${lib.concatLines (calls "public" cfg.checkout cfg.liveFiles)}
      ${lib.concatLines (calls "private" cfg.privateCheckout cfg.privateFiles)}
      if [ "$homie_blocked" -ne 0 ]; then
        exit 1
      fi
      set -- "''${homie_moves[@]}"
      while [ "$#" -gt 0 ]; do
        mkdir -p "$(dirname "$2")"
        mv "$1" "$2"
        echo "homie: moved $1 into $2; commit it in the private config checkout" >&2
        shift 2
      done
    '';
  };
}

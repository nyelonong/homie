{ config, lib, ... }:
let
  cfg = config.homie;

  # One shell-quoted "target source" pair per linked file, for the adoption check below.
  pairs = lib.mapAttrsToList (target: source: {
    target = lib.escapeShellArg target;
    source = lib.escapeShellArg "${cfg.checkout}/${source}";
  }) cfg.liveFiles;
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
  };

  config = lib.mkIf (cfg.liveFiles != { }) {
    home.file = lib.mapAttrs (_: source: {
      source = config.lib.file.mkOutOfStoreSymlink "${cfg.checkout}/${source}";
    }) cfg.liveFiles;

    # A live file that is still a plain file (an old seed or an app default) is removed only when
    # it already matches the checkout; otherwise the switch stops so no unsaved edit is lost.
    home.activation.adoptLiveFiles = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
      homie_blocked=0
      homie_adopt() {
        live="$HOME/$1"
        repo="$2"
        if [ ! -f "$repo" ]; then
          echo "homie: $repo is missing; clone homie to ${cfg.checkout} or set homie.checkout" >&2
          homie_blocked=1
        elif [ -f "$live" ] && [ ! -L "$live" ]; then
          if cmp -s "$live" "$repo"; then
            rm "$live"
          else
            echo "homie: $live has edits that are not in $repo." >&2
            echo "homie: copy it there (cp \"$live\" \"$repo\") or delete it, then switch again." >&2
            homie_blocked=1
          fi
        fi
      }
      ${lib.concatMapStrings (pair: ''
        homie_adopt ${pair.target} ${pair.source}
      '') pairs}
      if [ "$homie_blocked" -ne 0 ]; then
        exit 1
      fi
    '';
  };
}

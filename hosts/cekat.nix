{ ... }:
{
  imports = [ ./personal.nix ];

  # Zed is only used for quick reads and edits here, so homie leaves its settings alone.
  homie.zed.settings = "none";

  home.sessionVariables = {
    # go modules from the org are private: skip the proxy and checksum db
    GOPRIVATE = "github.com/cekataiofficial/*";
    GONOSUMDB = "github.com/cekataiofficial/*";
  };
}

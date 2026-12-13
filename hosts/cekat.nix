{ ... }:
{
  imports = [ ./personal.nix ];

  # Work Zed settings hold agent_servers.pi-acp, so they live in the private homie-private checkout.
  homie.zed.settings = "private";

  home.sessionVariables = {
    # go modules from the org are private: skip the proxy and checksum db
    GOPRIVATE = "github.com/cekataiofficial/*";
    GONOSUMDB = "github.com/cekataiofficial/*";
  };
}

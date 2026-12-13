{ ... }:
{
  imports = [ ./personal.nix ];

  # Work Zed settings hold agent_servers.pi-acp, which stays out of the public repository.
  homie.zed.linkSettings = false;

  home.sessionVariables = {
    # go modules from the org are private: skip the proxy and checksum db
    GOPRIVATE = "github.com/cekataiofficial/*";
    GONOSUMDB = "github.com/cekataiofficial/*";
  };
}

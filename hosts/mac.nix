{
  pkgs,
  config,
  lib,
  ...
}:
{
  programs.zsh.shellAliases = {
    k = "kubectl";
    kgp = "kubectl get pods";
    kgs = "kubectl get services";
    kgd = "kubectl get deployments";
    kgn = "kubectl get namespaces";
    kd = "kubectl describe";
    kl = "kubectl logs";
    klf = "kubectl logs -f";
    kex = "kubectl exec -it";
    kctx = "kubectl config use-context";
    kns = "kubectl config set-context --current --namespace";

    # senpai beside the current Rex pane
    sp = ''rex split -b "$REX_BLOCK" --split=right -- leaf browser --webkit http://senpai.localhost:7367/ >/dev/null'';
  };

  home.username = "zaki";
  home.homeDirectory = "/Users/zaki";

  home.packages = with pkgs; [
    # LLM
    apfel-llm
    llmfit

    # Networking
    cloudflared

    # NordPass picker over the np CLI, which is installed outside Nix
    (writeShellApplication {
      name = "npf";
      runtimeInputs = [
        fzf
        jq
      ];
      text = builtins.readFile ../scripts/npf.sh;
    })

    # Secrets
    infisical

    # macOS and PHP
    duti
    phpPackages.composer

    # Kubernetes and MongoDB
    kubectl
    mongosh
  ];

  # Each Rex file links into the checkout; Rex may keep its own files beside them.
  homie.liveFiles = lib.mapAttrs' (name: _: {
    name = ".config/rex/${name}";
    value = "config/rex/${name}";
  }) (lib.filterAttrs (_: type: type == "regular") (builtins.readDir ../config/rex));

  home.sessionVariables = {
    "GEMINI_CLI_HOME" = "${config.home.homeDirectory}/.gemini";
    "CINETIC_PYTHON" = "${config.home.homeDirectory}/.venvs/cinetic/bin/python";
    "EARSHOT_PYTHON" = "${config.home.homeDirectory}/.local/share/earshot/.venv/bin/python";
    "WARM_HEAP_BUDGET_MB" = "768";

    # Cekat's Go modules are private: skip the proxy and checksum db for that org.
    GOPRIVATE = "github.com/cekataiofficial/*";
    GONOSUMDB = "github.com/cekataiofficial/*";
  };
}

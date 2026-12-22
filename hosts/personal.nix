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
  };

  home.username = "zaki";
  home.homeDirectory = "/Users/zaki";

  home.packages = with pkgs; [
    # LLM
    apfel-llm
    hunk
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
    doppler
    infisical

    # macOS and PHP
    duti
    phpPackages.composer

    # Kubernetes and databases
    opentofu
    kubectl
    kubernetes-helm
    k9s
    mongosh
  ];

  # Rex's live config stays writable so plugins such as leaf can edit it; only seed missing files or legacy symlinks.
  home.activation.seedRex = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    for seed in ${../apps/rex}/*.lua; do
      live="$HOME/.config/rex/$(basename "$seed")"
      if [ -L "$live" ]; then
        rm "$live"
      fi
      if [ ! -f "$live" ]; then
        mkdir -p "$(dirname "$live")"
        install -m 0644 "$seed" "$live"
      fi
    done
  '';

  home.sessionVariables = {
    "GEMINI_CLI_HOME" = "${config.home.homeDirectory}/.gemini";
    "CINETIC_PYTHON" = "${config.home.homeDirectory}/.venvs/cinetic/bin/python";
    "EARSHOT_PYTHON" = "${config.home.homeDirectory}/.local/share/earshot/.venv/bin/python";
    "WARM_HEAP_BUDGET_MB" = "768";
  };
}

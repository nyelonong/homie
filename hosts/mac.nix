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

  # Each Rex file links into the checkout. init.lua is not one of them: leaf rewrites it whenever
  # one of its panes opens or closes.
  homie.liveFiles =
    lib.mapAttrs' (name: _: {
      name = ".config/rex/${name}";
      value = "config/rex/${name}";
    }) (lib.filterAttrs (_: type: type == "regular") (builtins.readDir ../config/rex))
    // {
      ".config/agy/statusline.sh" = "config/agy/statusline.sh";
      ".config/terminal-browser/settings.json" = "config/terminal-browser/settings.json";
    };

  home.activation.loadHomieInRex = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    rex_init="$HOME/.config/rex/init.lua"
    if [[ ! -v DRY_RUN ]] && ! grep -qsxF 'require("homie")' "$rex_init"; then
      mkdir -p "$(dirname "$rex_init")"
      {
        echo 'require("homie")'
        if [ -f "$rex_init" ]; then cat "$rex_init"; fi
      } > "$rex_init.homie"
      mv "$rex_init.homie" "$rex_init"
    fi
  '';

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

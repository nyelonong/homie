.PHONY: switch sync record update fmt check show clean help brew-bundle doctor
.PHONY: scan-secrets validate-zed zed-deploy zed-harvest
.PHONY: test-profiles test-bootstrap test-live-config test-zed test-doctor test-laptop-check test-gui-settings test-claude test-rex claude

PROFILE ?= mac
NIX_FILES := $(wildcard $(shell git ls-files --cached --others --exclude-standard -- '*.nix'))

switch: $(if $(filter mac,$(PROFILE)),record) ## Apply config for PROFILE (default: mac)
	nix run .#home-manager -- switch --flake .#$(PROFILE)

sync: ## Fast-forward this checkout, then apply config for PROFILE
	git pull --ff-only
	$(MAKE) switch PROFILE=$(PROFILE)

record: ## Save settings changed in apps to apps/macos/settings.json and commit that file
	python3 -B scripts/gui_settings.py record

claude: ## Install Claude Code with its rules, hooks, status line, and plugins
	scripts/claude-setup.sh

brew-bundle: ## Install the casks in Brewfile without upgrading installed ones
	brew bundle --file=Brewfile --no-upgrade

update: ## Update flake inputs, then apply
	nix flake update && $(MAKE) switch PROFILE=$(PROFILE)

fmt: validate-zed ## Format all Nix files and validate app settings
	nixfmt $(NIX_FILES)

validate-zed: ## The shared Zed settings must be one JSON object without the work-only agent_servers.pi-acp
	jq -e 'type == "object" and ((.agent_servers? // {}) | (type != "object" or (has("pi-acp") | not)))' apps/zed/settings.json >/dev/null

scan-secrets: ## Find secrets in the commits and in tracked changes
	nix shell --inputs-from . nixpkgs#gitleaks -c sh -ec '\
		gitleaks git --no-banner --redact --verbose .; \
		gitleaks git --no-banner --redact --verbose --pre-commit .; \
		gitleaks git --no-banner --redact --verbose --pre-commit --staged .'

test-profiles: ## Test profile ownership boundaries
	python3 -B -m unittest -v tests/test_profile_boundaries.py

test-bootstrap: ## Test fresh-machine and rerun behavior
	python3 -B -m unittest -v tests/test_bootstrap.py

test-live-config: ## Test the live config links into the checkout
	python3 -B -m unittest -v tests/test_live_config.py

test-zed: ## Test Zed seed, deployment, and harvesting behavior
	python3 -B -m unittest -v tests/test_zed_deployment.py

test-doctor: ## Test the stack health check against simulated system output
	python3 -B -m unittest -v tests/test_doctor.py

test-laptop-check: ## Test the swap and disk warnings against simulated system output
	python3 -B -m unittest -v tests/test_laptop_check.py

test-gui-settings: ## Test the record of settings changed in apps against simulated preferences
	python3 -B -m unittest -v tests/test_gui_settings.py

test-claude: ## Test the Claude status line and setup script
	python3 -B -m unittest -v tests/test_claude.py

test-rex: ## Load the Rex files with the installed rex; skipped without rex
	python3 -B -m unittest -v tests/test_rex_config.py

doctor: ## Check skhd, Secure Input, the Caps Lock remap, live links, app settings, and unsaved repository work (read-only)
	python3 scripts/doctor.py

check: scan-secrets validate-zed test-zed test-live-config test-doctor test-laptop-check test-gui-settings test-claude test-rex test-profiles test-bootstrap ## Run repository checks
	nix fmt -- --check $(NIX_FILES)
	sh -n bootstrap.sh
	sh -n scripts/claude-setup.sh
	bash -n claude/statusline-command.sh
	bash -n config/agy/statusline.sh
	nix run --inputs-from . nixpkgs#shellcheck -- bootstrap.sh scripts/claude-setup.sh

show: ## Inspect the flake outputs
	nix flake show

clean: ## Remove the result symlink
	rm -f result

zed-deploy: validate-zed ## Seed Zed with the shared repository settings
	@set -eu; \
	case "$(PROFILE)" in \
	  mac|wsl) seed=apps/zed/settings.json ;; \
	  *) echo "unsupported PROFILE=$(PROFILE)" >&2; exit 2 ;; \
	esac; \
	live="$$HOME/.config/zed/settings.json"; \
	if [ -L "$$live" ]; then echo "$$live links into the checkout; nothing to deploy"; exit 0; fi; \
	mkdir -p "$$(dirname "$$live")"; \
	tmp="$$(mktemp "$${live}.tmp.XXXXXX")"; \
	trap 'rm -f "$$tmp"' EXIT HUP INT TERM; \
	jq . "$${seed}" > "$$tmp"; \
	chmod 0644 "$$tmp"; \
	mv -f "$$tmp" "$$live"; \
	trap - EXIT HUP INT TERM

zed-harvest: validate-zed ## Pull live Zed settings back into the shared repository seed
	@set -eu; \
	live="$$HOME/.config/zed/settings.json"; \
	if [ ! -f "$$live" ]; then echo "missing Zed settings: $$live" >&2; exit 1; fi; \
	case "$(PROFILE)" in \
	  mac|wsl) ;; \
	  *) echo "unsupported PROFILE=$(PROFILE)" >&2; exit 2 ;; \
	esac; \
	tmp="$$(mktemp apps/zed/settings.json.tmp.XXXXXX)"; \
	trap 'rm -f "$$tmp"' EXIT HUP INT TERM; \
	jq -se 'if length != 1 or (.[0] | type) != "object" then error("live settings must contain exactly one JSON object") elif (.[0].agent_servers? // {} | if type == "object" then has("pi-acp") else false end) then error("live settings contain agent_servers.pi-acp; remove it before harvesting shared settings") else .[0] end' "$$live" > "$$tmp"; \
	chmod 0644 "$$tmp"; \
	mv -f "$$tmp" apps/zed/settings.json; \
	trap - EXIT HUP INT TERM

help: ## List targets
	@grep -E '^[[:alnum:]_-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

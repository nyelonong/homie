#!/bin/sh
set -eu

unset CLAUDE_CONFIG_DIR
galdr="${GALDR_DIR:-$HOME/Projects/personal/galdr}"
settings="$HOME/.claude/settings.json"

say() { printf '\n==> %s\n' "$*"; }
die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

[ -f "$galdr/install.sh" ] || die "missing $galdr/install.sh: clone https://github.com/nyelonong/galdr there or set GALDR_DIR"

export PATH="$PATH:$HOME/.local/bin"
if ! command -v claude >/dev/null 2>&1; then
  say "installing Claude Code"
  installer="$(curl --proto '=https' --tlsv1.2 -fsSL https://claude.ai/install.sh)"
  printf '%s\n' "$installer" | bash
fi
claude --version

say "installing the Galdr rules"
"$galdr/install.sh" install claude

say "setting up the rtk hook and the status line"
mkdir -p "$HOME/.claude"
[ -f "$settings" ] || printf '{}\n' >"$settings"
rtk init -g --hook-only --auto-patch
# shellcheck disable=SC2016 # Claude Code expands $HOME when it runs the command.
updated="$(jq '.statusLine //= {type: "command", command: "bash \"$HOME/.claude/statusline-command.sh\""}' "$settings")"
if [ "$(jq -S . "$settings")" != "$(printf '%s\n' "$updated" | jq -S .)" ]; then
  target="$(realpath "$settings")"
  draft="$(mktemp "$target.XXXXXX")"
  printf '%s\n' "$updated" >"$draft"
  mv "$draft" "$target"
fi

if ! claude auth status >/dev/null 2>&1; then
  say "plugins skipped: log in with claude, then run make claude again"
  exit 0
fi

say "installing plugins"
installed="$(claude plugin list)"
marketplaces="$(claude plugin marketplace list)"
while read -r plugin repo; do
  case "$installed" in *"$plugin"*) continue ;; esac
  case "$marketplaces" in
    *"$repo"*) ;;
    *)
      claude plugin marketplace add "$repo" </dev/null
      marketplaces="$marketplaces $repo"
      ;;
  esac
  claude plugin install "$plugin" </dev/null
done <<'PLUGINS'
gopls-lsp@claude-plugins-official anthropics/claude-plugins-official
typescript-lsp@claude-plugins-official anthropics/claude-plugins-official
swift-lsp@claude-plugins-official anthropics/claude-plugins-official
diagram-design@diagram-design cathrynlavery/diagram-design
PLUGINS

say "Claude Code is ready"

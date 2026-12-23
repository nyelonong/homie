{ pkgs, ... }:
{
  # Claude Code itself updates outside Nix; scripts/claude-setup.sh installs it.
  home.packages = [ pkgs.rtk ];
  homie.liveFiles.".claude/statusline-command.sh" = "claude/statusline-command.sh";
}

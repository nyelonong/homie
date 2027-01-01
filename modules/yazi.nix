{ pkgs, ... }:
{
  programs.yazi = {
    enable = true;
    enableZshIntegration = true;
    plugins.toggle-pane = pkgs.yaziPlugins.toggle-pane;
    settings = {
      mgr.ratio = [
        1
        2
        5
      ];
      preview = {
        max_width = 2000;
        max_height = 2000;
      };
    };
    keymap.mgr.prepend_keymap = [
      {
        on = "T";
        run = "plugin toggle-pane max-preview";
        desc = "Maximize or restore the preview";
      }
    ];
  };
}

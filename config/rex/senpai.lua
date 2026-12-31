local notify = require("notify")

rex.action{
  name = "senpai",
  title = "senpai: Open Beside",
  category = "senpai",
  keywords = "senpai tasks review inbox",
  run = function(ctx)
    local _, err = rex.call("session.new_split", {
      session_id = ctx.session_id,
      anchor_id = ctx.block_id,
      direction = "horizontal",
      side = "after",
      focus = true,
      layout = rex.layout.block{
        flavor = "com.superlogical.terminal.shell",
        label = "senpai",
        options = { command = { "/opt/homebrew/bin/leaf", "browser", "--webkit", "http://senpai.localhost:7367/" } },
      },
    })
    if err then notify("senpai", "Could not open the pane: " .. tostring(err)) end
  end,
}

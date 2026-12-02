rex.bind("shift+cmd+f", "client.window.fullscreen.toggle")

require("vpn")
require("nordpass")
require("files")

local leaf_plugin = os.getenv("HOME") .. "/.config/rex/plugins/leaf/init.lua"
if io.open(leaf_plugin) then
  dofile(leaf_plugin).setup({ bin = { "/opt/homebrew/bin/leaf" } })
end

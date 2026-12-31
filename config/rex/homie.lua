rex.bind("shift+cmd+f", "client.window.fullscreen.toggle")

require("vpn")
require("nordpass")
require("files")
require("senpai")

local machine_only_config = os.getenv("HOME") .. "/.config/rex/local.lua"
local machine_only_file = io.open(machine_only_config)
if machine_only_file then
  machine_only_file:close()
  dofile(machine_only_config)
end

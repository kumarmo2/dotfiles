local toggle_inbuilt_monitor = function()
  local is_enabled = hl.get_monitor("eDP-1") ~= nil

  hl.monitor({ output = "eDP-1", disabled = not is_enabled })
  hl.notification.create({
    text = tostring(is_enabled),
    timeout = 3000
  })
end

hl.bind(mainMod .. " + SHIFT + M", toggle_inbuilt_monitor)

hl.monitor({
  output = "eDP-1",
  mode = "preferred",
  position = "0x0",
  scale = "1",
})


hl.config({
  xwayland = {
    force_zero_scaling = true, -- Unscale XWayland
  },
  --env = GDK_SCALE, 1.25                   # GDK Scaling Factor
})

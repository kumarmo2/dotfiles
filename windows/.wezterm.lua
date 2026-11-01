local wezterm = require 'wezterm'
local act = wezterm.action

local leader = { key = "a", mods = "CTRL", timeout_milliseconds = 1000 }
local keys = {
  -- This will create a new split and run your default program inside it
  {
    key = ';',
    mods = 'LEADER',
    action = wezterm.action.SplitHorizontal { domain = 'CurrentPaneDomain' },
  },
  {
    key = "'",
    mods = 'LEADER',
    action = wezterm.action.SplitVertical { domain = 'CurrentPaneDomain' },
  },
  {
    key = 'x',
    mods = 'LEADER',
    action = wezterm.action.CloseCurrentPane { confirm = false },
  },
  { key = 'p', mods = 'LEADER', action = act.PaneSelect },
  {
    key = 'n',
    mods = 'LEADER',
    action = act.SpawnTab 'CurrentPaneDomain',
  },
  { key = 'LeftArrow', mods = 'LEADER', action = act.ActivatePaneDirection 'Left' },
  { key = 'DownArrow', mods = 'LEADER', action = act.ActivatePaneDirection 'Down' },
  { key = 'UpArrow', mods = 'LEADER', action = act.ActivatePaneDirection 'Up' },
  { key = 'RightArrow', mods = 'LEADER', action = act.ActivatePaneDirection 'Right' },
  { key = 'h', mods = 'LEADER', action = act.ActivatePaneDirection 'Left' },
  { key = 'j', mods = 'LEADER', action = act.ActivatePaneDirection 'Down' },
  { key = 'k', mods = 'LEADER', action = act.ActivatePaneDirection 'Up' },
  { key = 'l', mods = 'LEADER', action = act.ActivatePaneDirection 'Right' },
   {
    key = 'LeftArrow',
    mods = 'LEADER|CTRL',
    action = act.AdjustPaneSize { 'Left', 10 },
  },
  {
    key = 'DownArrow',
    mods = 'LEADER|CTRL',
    action = act.AdjustPaneSize { 'Down', 10 },
  },
  { key = 'UpArrow', mods = 'LEADER|CTRL', action = act.AdjustPaneSize { 'Up', 10 } },
  {
    key = 'RightArrow',
    mods = 'LEADER|CTRL',
    action = act.AdjustPaneSize { 'Right', 10 },
  },
}

  -- local default_prog = {
  --   'pwsh.exe', '-NoLogo', '-NoExit', '-Command',
  --   [[
  --     Import-Module "C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\Tools\Microsoft.VisualStudio.DevShell.dll";
  --     Enter-VsDevShell -VsInstallPath "C:\Program Files\Microsoft Visual Studio\2022\Community" -SkipAutomaticLocation -DevCmdArguments "-arch=x64";
  --     Write-Host "MSVC environment ready in PowerShell."
  --   ]]
  -- }
  local default_prog = {
    'pwsh.exe', '-NoLogo', '-NoExit'
  }

  -- local default_prog = {
  --   'pwsh.exe', '-NoLogo', '-NoExit'
  -- }

return {
  leader = leader,
  default_prog = default_prog,
  keys = keys,
  automatically_reload_config = true
}


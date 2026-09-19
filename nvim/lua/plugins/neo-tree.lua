local keyMaps = {
  ["<leader>n"] = "<Cmd>Neotree float toggle reveal<CR>",
  ["<leader>]"] = "<Cmd>Neotree right<CR>",
  ["<leader>["] = "<Cmd>Neotree left<CR>",
}

local keys = {}
for keyMap, _ in pairs(keyMaps) do
  table.insert(keys, keyMap);
end


return {
  {
    "nvim-neo-tree/neo-tree.nvim",
    branch = "v3.x",
    dependencies = {
      "nvim-lua/plenary.nvim",
      "MunifTanjim/nui.nvim",
      "nvim-tree/nvim-web-devicons", -- optional, but recommended
    },
    keys = keys,
    config = function()
      for key, value in pairs(keyMaps) do
        vim.keymap.set("n", key, value);
      end
      require('neo-tree').setup({
        filesystem = {
          filtered_items = {
            hide_dotfiles = false,
            visible = true,
            hide_gitignored = true,
            always_show_by_pattern = {
              ".env*"
            }
          },
          follow_current_file = {
            enabled = true
          }
        }
      })
    end,
  }
}

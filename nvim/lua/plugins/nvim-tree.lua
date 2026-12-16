return {
  {
    'kyazdani42/nvim-tree.lua',
    event = 'VeryLazy',
    config = function()
      local nvim_tree = require("nvim-tree")
      local nvim_api = require("nvim-tree.api")
      local config = {
        view = {
          side = 'right'
        },
        update_focused_file = {
          enable = true,
        },
      }
      nvim_tree.setup(config)
      local tree_options = { focus = true, find_file = true };
      vim.keymap.set('n', '<leader>n', function()
        nvim_api.tree.toggle(tree_options)
      end, { silent = true })

      vim.keymap.set('n', '<leader>[', function()
        nvim_api.tree.toggle(tree_options)
        vim.cmd('wincmd H')
        nvim_api.tree.resize()
      end, { silent = true })
    end,
  },
}

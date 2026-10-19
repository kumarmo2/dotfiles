return {
  {
    'nvim-treesitter/nvim-treesitter',
    branch = 'main',
    lazy = false,
    build = ':TSUpdate',
    config = function()
      local treesitter = require('nvim-treesitter')
      treesitter.setup({})
      treesitter.install({
        'rust', 'c', 'go', 'css', 'html', 'lua', 'javascript', 'typescript', 'python', 'c_sharp',
        'markdown', 'markdown_inline', 'zig', 'caddy',
      })

      vim.api.nvim_create_autocmd('FileType', {
        group = vim.api.nvim_create_augroup('UserTreesitter', { clear = true }),
        callback = function(event)
          -- Leave buffers without an installed parser on their normal syntax/indent settings.
          if pcall(vim.treesitter.start, event.buf) then
            vim.bo[event.buf].indentexpr = "v:lua.require'nvim-treesitter'.indentexpr()"
          end
        end,
      })

      vim.opt.foldlevel = 20
      vim.opt.foldmethod = 'expr'
      vim.opt.foldexpr = 'v:lua.vim.treesitter.foldexpr()'
      -- Use :InspectTree and :EditQuery instead of the retired playground module.
    end,
  },
  {
    'nvim-treesitter/nvim-treesitter-textobjects',
    branch = 'main',
    lazy = false,
    dependencies = { 'nvim-treesitter/nvim-treesitter' },
    config = function()
      require('nvim-treesitter-textobjects').setup({
        select = { lookahead = true },
        move = { set_jumps = true },
      })

      local select = {
        ['aa'] = '@parameter.outer',
        ['ia'] = '@parameter.inner',
        ['af'] = '@function.outer',
        ['if'] = '@function.inner',
        ['ac'] = '@class.outer',
        ['ic'] = '@class.inner',
        ['ii'] = '@conditional.inner',
        ['ai'] = '@conditional.outer',
        ['il'] = '@loop.inner',
        ['al'] = '@loop.outer',
        ['at'] = '@comment.outer',
      }
      local move = {
        goto_next_start = { [']m'] = '@function.outer', [']]'] = '@class.outer' },
        goto_next_end = { [']M'] = '@function.outer', [']['] = '@class.outer' },
        goto_previous_start = { ['[m'] = '@function.outer', ['[['] = '@class.outer' },
        goto_previous_end = { ['[M'] = '@function.outer', ['[]'] = '@class.outer' },
      }

      vim.api.nvim_create_autocmd('FileType', {
        group = vim.api.nvim_create_augroup('UserTreesitterTextobjects', { clear = true }),
        callback = function(event)
          if not vim.treesitter.get_parser(event.buf) then
            return
          end
          for key, capture in pairs(select) do
            vim.keymap.set({ 'x', 'o' }, key, function()
              require('nvim-treesitter-textobjects.select').select_textobject(capture, 'textobjects')
            end, { buffer = event.buf, desc = 'Select ' .. capture })
          end
          for method, mappings in pairs(move) do
            for key, capture in pairs(mappings) do
              vim.keymap.set({ 'n', 'x', 'o' }, key, function()
                require('nvim-treesitter-textobjects.move')[method](capture, 'textobjects')
              end, { buffer = event.buf, desc = method .. ' ' .. capture })
            end
          end
        end,
      })
    end,
  },
}

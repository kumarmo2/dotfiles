return { {
  'saghen/blink.cmp',
  version = '1.*',

  ---@module 'blink.cmp'
  ---@type blink.cmp.Config
  opts = {
    -- See :h blink-cmp-config-keymap for defining your own keymap
    keymap = {
      preset = 'default',
      ['<Tab>'] = {},
      ['<C-j>'] = { 'select_next', 'fallback' },
      ['<C-k>'] = { 'select_prev', 'fallback' },
      ['<CR>'] = {
        function(cmp)
          if cmp.snippet_active() then
            return cmp.accept()
          else
            return cmp.select_and_accept()
          end
        end,
        'snippet_forward',
        'fallback'
      },
    },

    appearance = {
      nerd_font_variant = 'mono'
    },

    completion = { documentation = { auto_show = true } },

    sources = {
      default = { 'lsp', 'path', 'buffer' },
      providers = {
        lsp = { fallbacks = {} },
      },
    },
    fuzzy = {
      implementation = 'prefer_rust_with_warning',
      sorts = {
        function(a, b)
          local a_lsp = a.source_id == 'lsp'
          local b_lsp = b.source_id == 'lsp'
          if a_lsp ~= b_lsp then
            return a_lsp
          end
        end,
        'score',
        'sort_text',
      },
    }
  },
  opts_extend = { "sources.default" }
} }

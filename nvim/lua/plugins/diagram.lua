return {
  {
    '3rd/diagram.nvim',
    ft = 'markdown',
    dependencies = {
      {
        '3rd/image.nvim',
        build = false,
        opts = {
          backend = 'kitty',
          processor = 'magick_cli',
          integrations = {
            markdown = { enabled = false },
            neorg = { enabled = false },
            asciidoc = { enabled = false },
            rst = { enabled = false },
            typst = { enabled = false },
          },
          max_width_window_percentage = 100,
          max_height_window_percentage = 60,
        },
      },
    },
    opts = function()
      -- Reuse the system browser instead of downloading Puppeteer's Chromium.
      local puppeteer_config = vim.fn.stdpath('cache') .. '/mermaid-puppeteer.json'
      vim.fn.writefile({ vim.json.encode({ executablePath = vim.fn.exepath('chromium') }) }, puppeteer_config)
      return {
        integrations = { require('diagram.integrations.markdown') },
        renderer_options = {
          mermaid = {
            theme = 'dark',
            background = 'transparent',
            cli_args = { '-p', puppeteer_config },
          },
        },
      }
    end,
    keys = {
      {
        '<leader>md',
        function()
          require('diagram').show_diagram_hover()
        end,
        ft = 'markdown',
        desc = 'Preview diagram in a new tab',
      },
    },
  },
}

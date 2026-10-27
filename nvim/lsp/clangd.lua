return {
  cmd = {
    'clangd',
    '--clang-tidy',
    '--background-index',
    '--offset-encoding=utf-8',
  },
  root_markers = { '.clangd', 'compile_commands.json' },
  filetypes = { 'c', 'cpp' },
  capabilities = {
    textDocument = {
      completion = {}
    },
  },
  on_attach = function(client)
    -- NOTE: purposefully disabling completion, as i want to learn more about the language.
    -- but i am not stopping other lsp capabilities.
    client.server_capabilities.completionProvider = nil
  end,
}

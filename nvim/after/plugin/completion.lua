-- Native buffer and LSP/omni completion, without a completion plugin.
vim.opt.completeopt = { 'menu', 'menuone', 'noselect', 'fuzzy' }

-- Buffer completion selects immediately; restore 'noselect' for LSP/omni
-- completion afterward. Keep the override local to the current buffer.
local completion_options = {}
local function restore_completion_options(buf)
  if completion_options[buf] then
    if vim.api.nvim_buf_is_valid(buf) then
      vim.bo[buf].completeopt = completion_options[buf]
    end
    completion_options[buf] = nil
  end
end

vim.api.nvim_create_autocmd({ 'CompleteDone', 'InsertLeave', 'BufLeave' }, {
  group = vim.api.nvim_create_augroup('NativeCompletionOptions', { clear = true }),
  callback = function(event)
    restore_completion_options(event.buf)
  end,
})

for _, key in ipairs({ '<C-n>', '<C-p>' }) do
  vim.keymap.set('i', key, function()
    if vim.fn.pumvisible() == 0 then
      local buf = vim.api.nvim_get_current_buf()
      completion_options[buf] = completion_options[buf] or vim.bo.completeopt
      local options = vim.opt_local.completeopt:get()
      options = vim.tbl_filter(function(option)
        return option ~= 'noselect' and option ~= 'noinsert'
      end, options)
      vim.opt_local.completeopt = options
    end
    return key
  end, { expr = true, desc = 'Buffer completion ' .. (key == '<C-n>' and 'next' or 'previous') })
end

vim.keymap.set('i', '<C-Space>', function()
  restore_completion_options(vim.api.nvim_get_current_buf())
  vim.opt_local.completeopt:append('noselect')
  return vim.fn.pumvisible() == 1 and '<C-e><C-x><C-o>' or '<C-x><C-o>'
end, { expr = true, desc = 'LSP/omni completion' })

-- Request fresh omni/LSP candidates after deleting a character, rather than
-- only filtering the candidates fetched for the old prefix.
vim.keymap.set('i', '<BS>', function()
  if vim.fn.pumvisible() == 1 then
    local info = vim.fn.complete_info({ 'mode', 'items' })
    -- Native LSP replies use complete() asynchronously, which reports "eval"
    -- rather than "omni" mode. Identify those candidates by their LSP metadata.
    local is_lsp = vim.iter(info.items):any(function(item)
      return type(item.user_data) == 'table'
        and vim.tbl_get(item.user_data, 'nvim', 'lsp') ~= nil
    end)
    if info.mode == 'omni' or is_lsp then
      return '<C-e><BS><C-x><C-o>'
    end
  end
  return '<BS>'
end, { expr = true, desc = 'Backspace and refresh LSP/omni completion' })

-- Navigate native completion menus; preserve Insert-mode defaults otherwise.
vim.keymap.set('i', '<C-j>', function()
  return vim.fn.pumvisible() == 1 and '<C-n>' or '<C-j>'
end, { expr = true, desc = 'Next completion' })

vim.keymap.set('i', '<C-k>', function()
  return vim.fn.pumvisible() == 1 and '<C-p>' or '<C-k>'
end, { expr = true, desc = 'Previous completion' })

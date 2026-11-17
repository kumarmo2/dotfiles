vim.opt.grepprg = 'rg --vimgrep --fixed-strings --ignore-case --follow'
vim.opt.grepformat = '%f:%l:%c:%m'

local last_search = ''

vim.keymap.set('n', '<leader>sg', function()
  local input = vim.fn.input('Grep: ', last_search)
  if input == '' then
    return
  end

  last_search = input

  -- silent suppresses command output; grep! fills quickfix without jumping to the first match.
  vim.cmd('silent grep! ' .. vim.fn.shellescape(input))
  vim.cmd('copen')
end, { desc = 'Grep and open quickfix' })

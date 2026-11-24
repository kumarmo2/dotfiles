vim.g.netrw_liststyle = 3

vim.keymap.set('n', '<leader>n', '<Cmd>Lexplore<CR>', { desc = 'Toggle netrw tree' })
vim.keymap.set('n', '<leader>]', '<Cmd>Lexplore!<CR>', { desc = 'Toggle netrw tree on the right' })

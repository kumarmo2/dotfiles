vim.opt_local.makeprg = 'zig build'
vim.opt_local.errorformat = '%f:%l:%c: %t%*[^:]: %m'

vim.api.nvim_create_autocmd('BufWritePost', {
  group = vim.api.nvim_create_augroup('ZigFmt' .. vim.api.nvim_get_current_buf(), { clear = true }),
  buffer = 0,
  callback = function()
    vim.fn.system({ 'zig', 'fmt', vim.api.nvim_buf_get_name(0) })
    if vim.v.shell_error == 0 then
      vim.cmd('checktime')
    else
      vim.notify('zig fmt failed', vim.log.levels.ERROR)
    end
  end,
})

vim.api.nvim_buf_set_keymap(0, 'n', '<leader>bp', ':Make<CR>', { silent = true, noremap = true })



vim.api.nvim_create_user_command('Make', function()
  local logfile = '/tmp/zig_build.log'
  vim.g.zig_building = true
  if package.loaded.lualine then
    require('lualine').refresh()
  end
  local job = vim.fn.jobstart('zig build > ' .. logfile .. ' 2>&1', {
    on_exit = function(_, code)
      vim.g.zig_building = false
      if package.loaded.lualine then
        require('lualine').refresh()
      end
      if code == 0 then
        local qlist = vim.fn.getqflist()
        if qlist == nil or #qlist == 0 then
          vim.cmd("cclose")
          -- vim.cmd('vertical topleft copen 80')
          return
        end
        -- clear any previos quickfix list
        vim.fn.setqflist({})
        vim.cmd("cclose")
      else
        vim.cmd('cgetfile ' .. logfile) -- 'cgetfile' only updates the errorfile but don't jump to the error.
        vim.cmd('vertical topleft copen 80')
      end
    end,
  })
  if job <= 0 then
    vim.g.zig_building = false
    if package.loaded.lualine then require('lualine').refresh() end
    vim.notify('Could not start Zig build', vim.log.levels.ERROR)
  end
end, {})

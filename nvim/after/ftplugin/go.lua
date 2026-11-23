-- Build / quickfix integration (go)
vim.opt_local.makeprg = 'go build'
vim.opt_local.errorformat = table.concat({
  -- Ignore command echo / noise
  '%-Ggo build%.%#',
  '%-Gmake:%.[^:]:%m',
  -- Ignore package header lines like: "# my/module/pkg"
  '%-G#%.%#',
  -- Typical go build errors:
  --   ./main.go:4:2: message
  '%f:%l:%c: %m',
  -- Sometimes no column:
  '%f:%l: %m',
}, ',')

vim.api.nvim_create_autocmd('BufWritePost', {
  group = vim.api.nvim_create_augroup('GoFmt' .. vim.api.nvim_get_current_buf(), { clear = true }),
  buffer = 0,
  callback = function()
    local output = vim.fn.system({ 'gofmt', '-w', vim.api.nvim_buf_get_name(0) })
    if vim.v.shell_error == 0 then
      vim.cmd('checktime')
    else
      vim.notify('gofmt failed: ' .. output, vim.log.levels.ERROR)
    end
  end,
})

vim.api.nvim_buf_set_keymap(0, 'n', '<leader>bp', ':Make<CR>', { silent = true, noremap = true })

vim.api.nvim_buf_create_user_command(0, 'Make', function()
  local logfile = '/tmp/go_build.log'
  vim.g.go_building = true
  if package.loaded.lualine then
    require('lualine').refresh()
  end

  local out = {}
  local function append(_, data)
    if not data then return end
    for _, line in ipairs(data) do
      if line ~= '' then table.insert(out, line) end
    end
  end

  local job = vim.fn.jobstart({ 'go', 'build' }, {
    stdout_buffered = true,
    stderr_buffered = true,
    on_stdout = append,
    on_stderr = append,
    on_exit = function(_, code)
      vim.g.go_building = false
      if package.loaded.lualine then
        require('lualine').refresh()
      end
      vim.fn.writefile(out, logfile)

      if code == 0 then
        vim.fn.setqflist({})
        vim.cmd('cclose')
        return
      end

      vim.cmd('cgetfile ' .. logfile)
      vim.cmd('vertical topleft copen 80')
    end,
  })
  if job <= 0 then
    vim.g.go_building = false
    if package.loaded.lualine then
      require('lualine').refresh()
    end
    vim.notify('Could not start Go build', vim.log.levels.ERROR)
  end
end, {})

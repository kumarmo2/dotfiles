-- Short diagnostics are easier to parse reliably than Cargo's multiline output.
vim.opt_local.makeprg = 'cargo build --message-format=short --color=never'
local errorformat = '%f:%l:%c: %t%*[^:]: %m,%-G%.%#'
vim.opt_local.errorformat = errorformat

local function project_root(buf)
  return vim.fs.root(buf, 'Cargo.toml')
end

local function refresh_status(building)
  vim.g.rust_building = building
  if package.loaded.lualine then
    require('lualine').refresh()
  end
end

vim.api.nvim_create_autocmd('BufWritePost', {
  group = vim.api.nvim_create_augroup('RustFmt' .. vim.api.nvim_get_current_buf(), { clear = true }),
  buffer = 0,
  callback = function(event)
    local root = project_root(event.buf)
    if not root then
      vim.notify('cargo fmt skipped: no Cargo.toml found', vim.log.levels.WARN)
      return
    end
    -- Cargo fmt can touch other files. Never format stale on-disk versions
    -- while another Rust buffer contains unsaved edits (including workspace members).
    for _, buf in ipairs(vim.api.nvim_list_bufs()) do
      if vim.api.nvim_buf_is_loaded(buf) and vim.bo[buf].modified
          and vim.bo[buf].filetype == 'rust' then
        vim.notify('cargo fmt skipped: save other Rust buffers first', vim.log.levels.WARN)
        return
      end
    end
    local ok, result = pcall(function()
      return vim.system({ 'cargo', 'fmt' }, { cwd = root, text = true }):wait()
    end)
    if ok and result.code == 0 then
      -- Reload changed files, but never discard unsaved buffer contents.
      for _, buf in ipairs(vim.api.nvim_list_bufs()) do
        if vim.api.nvim_buf_is_loaded(buf) and not vim.bo[buf].modified
            and vim.bo[buf].filetype == 'rust' then
          vim.cmd('checktime ' .. buf)
        end
      end
    else
      local message = ok and (result.stderr or result.stdout or '') or tostring(result)
      vim.notify('cargo fmt failed: ' .. message, vim.log.levels.ERROR)
    end
  end,
})

vim.keymap.set('n', '<leader>bp', '<cmd>Make<CR>', { buffer = true, silent = true })

vim.api.nvim_buf_create_user_command(0, 'Make', function()
  if vim.g.rust_building then
    vim.notify('Rust build already running', vim.log.levels.WARN)
    return
  end
  local root = project_root(0)
  if not root then
    vim.notify('Cannot build Rust: no Cargo.toml found', vim.log.levels.ERROR)
    return
  end
  local logfile = '/tmp/rust_build.log'
  local output = {}
  local function append(_, data)
    for _, line in ipairs(data or {}) do
      if line ~= '' then
        output[#output + 1] = line
      end
    end
  end

  refresh_status(true)
  local job = vim.fn.jobstart({ 'cargo', 'build', '--message-format=short', '--color=never' }, {
    cwd = root,
    stdout_buffered = true,
    stderr_buffered = true,
    on_stdout = append,
    on_stderr = append,
    on_exit = function(_, code)
      refresh_status(false)
      vim.fn.writefile(output, logfile)
      if code == 0 then
        vim.fn.setqflist({})
        vim.cmd('cclose')
        return
      end
      -- Resolve paths against the build directory, even if the user changed cwd
      -- or switched to a different filetype while the build was running.
      local lines = {}
      for _, line in ipairs(output) do
        lines[#lines + 1] = line:gsub('^(.-):(%d+):(%d+):', function(file, row, col)
          if not vim.startswith(file, '/') then
            file = root .. '/' .. file
          end
          return file .. ':' .. row .. ':' .. col .. ':'
        end)
      end
      -- Like :cgetfile, populate quickfix without jumping to an error.
      vim.fn.setqflist({}, ' ', { title = 'cargo build (' .. root .. ')', lines = lines, efm = errorformat })
      vim.cmd('vertical topleft copen 80')
      if #vim.fn.getqflist() == 0 then
        vim.notify('Cargo build failed; see ' .. logfile, vim.log.levels.ERROR)
      end
    end,
  })
  if job <= 0 then
    refresh_status(false)
    vim.notify('Could not start Rust build', vim.log.levels.ERROR)
  end
end, {})

-- Per-machine editor CLI. On this machine: code. Elsewhere: codium, zed, etc.
-- If the name is a fish/bash function (not in PATH), set vim.g.open_in_external_editor_shell = 'fish'.
local external_editor = vim.g.open_in_external_editor or 'code'

local function login_shell_argv(shell, cmd)
  local shell_base = vim.fn.fnamemodify(shell, ':t')
  if shell_base == 'fish' then
    return { shell, '-i', '-c', cmd }
  end
  return { shell, '-lc', cmd }
end

local function open_in_vscode()
  local dir = vim.fn.fnamemodify(vim.fn.getcwd(), ':p')
  dir = vim.fn.fnamemodify(dir, ':.')

  local exe = vim.fn.exepath(external_editor)
  if exe ~= '' then
    vim.fn.jobstart(
      { external_editor, '--reuse-window', dir },
      { detach = true, cwd = dir }
    )
    return
  end

  local shell = vim.g.open_in_external_editor_shell or vim.env.SHELL or 'fish'
  if vim.fn.executable(shell) == 0 then
    vim.notify(
      ('OpenInVsCode: %q not in PATH and shell %q not executable'):format(
        external_editor,
        shell
      ),
      vim.log.levels.ERROR
    )
    return
  end

  -- Shell functions/aliases (e.g. fish `code` → open -a); pass folder only, not VS Code CLI flags.
  local cmd = string.format('%s %s', external_editor, vim.fn.shellescape(dir))
  vim.fn.jobstart(login_shell_argv(shell, cmd), { detach = true, cwd = dir })
end

vim.api.nvim_create_user_command('OpenInVsCode', open_in_vscode, {
  desc = 'Open Neovim cwd in external editor (VS Code / Codium / Zed)',
})

vim.keymap.set('n', '<leader>ov', '<cmd>OpenInVsCode<CR>', { desc = 'Open cwd in VS Code' })

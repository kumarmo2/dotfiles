vim.g.netrw_liststyle = 3

local function find_tree_row(win, parts, suffix, parents, attempted)
  local buf = vim.api.nvim_win_get_buf(win)
  local expanded = vim.w[win].netrw_treedict or {}
  local matches_parent = { [0] = true }
  local start = math.max(0, (vim.w[win].netrw_bannercnt or 0) - 1)
  for i, line in ipairs(vim.api.nvim_buf_get_lines(buf, start, -1, false)) do
    -- Netrw renders each level with an ASCII or Unicode tree prefix.
    local depth, col = 0, 1
    while line:sub(col, col + 1) == '| ' or line:sub(col, col + 3) == '│ ' do
      local width = line:sub(col, col) == '|' and 2 or 4
      depth, col = depth + 1, col + width
    end
    if depth > 0 and depth <= #parts then
      local entry = line:sub(col)
      local part = parts[depth]
      if depth < #parts then
        local parent = parents[depth]
        matches_parent[depth] = matches_parent[depth - 1] and
            (entry == part .. parent.marker or (parent.marker == '@' and entry == part .. '@/'))
        if matches_parent[depth] and not attempted[depth]
            and not (expanded[parent.path] or expanded[parent.path .. '/']
              or expanded[parent.path .. parent.marker] or expanded[parent.path .. parent.marker .. '/']) then
          return { start + i, col - 1 }, depth
        end
      elseif matches_parent[depth - 1] and entry == part .. suffix then
        return { start + i, col - 1 }
      end
    end
  end
end

local function reveal_in_tree(win, file)
  local root = vim.w[win].netrw_treetop
  if vim.bo.filetype ~= 'netrw' or vim.w[win].netrw_liststyle ~= 3
      or not root or root:find('://', 1, true) then
    return
  end

  local relative = vim.fs.relpath(root, file)
  if not relative then
    return
  end
  local parts = vim.split(relative, '/', { plain = true })
  local file_type = vim.fn.getftype(file)
  local suffix = ({ link = '@', socket = '=', fifo = '|' })[file_type]
      or (file_type == 'file' and vim.fn.executable(file) == 1 and '*' or '')
  local parents, attempted = {}, {}
  local path = root
  for depth = 1, #parts - 1 do
    path = vim.fs.joinpath(path, parts[depth])
    if vim.fn.isdirectory(path) ~= 1 then
      return
    end
    parents[depth] = { path = path, marker = vim.fn.getftype(path) == 'link' and '@' or '/' }
  end

  local view = vim.fn.winsaveview()
  for _ = 1, #parts do
    local row, depth = find_tree_row(win, parts, suffix, parents, attempted)
    if not row then
      break
    end
    vim.api.nvim_win_set_cursor(win, row)
    if not depth then
      return
    end
    -- Use netrw's own Enter mapping to expand only ancestors of the file.
    attempted[depth] = true
    vim.cmd.normal({ args = { '\r' } })
    if vim.api.nvim_get_current_win() ~= win or vim.bo.filetype ~= 'netrw' then
      return
    end
  end
  vim.fn.winrestview(view)
end

local function toggle_tree(right)
  local buf = vim.api.nvim_get_current_buf()
  local file = vim.api.nvim_buf_get_name(buf)
  local reveal = vim.bo[buf].buftype == '' and vim.bo[buf].filetype ~= 'netrw'
      and file ~= '' and not file:find('://', 1, true)
      and vim.fs.relpath(vim.fn.getcwd(), file) ~= nil
  local previous_windows = vim.api.nvim_tabpage_list_wins(0)

  vim.cmd(right and 'Lexplore!' or 'Lexplore')
  local win = vim.api.nvim_get_current_win()
  if reveal and not vim.tbl_contains(previous_windows, win) then
    reveal_in_tree(win, file)
  end
end

vim.keymap.set('n', '<leader>n', function() toggle_tree(true) end, { desc = 'Toggle netrw tree on the right' })
vim.keymap.set('n', '<leader>[', function() toggle_tree(false) end, { desc = 'Toggle netrw tree on the left' })
vim.keymap.set('n', '<leader>]', function() toggle_tree(true) end, { desc = 'Toggle netrw tree on the right' })

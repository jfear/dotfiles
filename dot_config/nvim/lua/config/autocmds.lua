-- Autocmds are automatically loaded on the VeryLazy event
-- Default autocmds that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/autocmds.lua
--
-- Add any additional autocmds here
-- with `vim.api.nvim_create_autocmd`
--
-- Or remove existing autocmds by their group name (which is prefixed with `lazyvim_` for the defaults)
-- e.g. vim.api.nvim_del_augroup_by_name("lazyvim_wrap_spell")

-- Pick up edits made by pi agents (or any external tool) while the file is
-- open. LazyVim only checks on FocusGained/TermClose, and focus events are
-- not reliable through zellij, so also check when idle / on buffer enter.
vim.api.nvim_create_autocmd({ "BufEnter", "CursorHold", "CursorHoldI" }, {
  desc = "checktime: reload buffers changed on disk by external agents",
  callback = function()
    vim.cmd("checktime")
  end,
})


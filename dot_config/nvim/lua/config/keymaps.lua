-- Keymaps are automatically loaded on the VeryLazy event
-- Default keymaps that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/keymaps.lua
-- Add any additional keymaps here

-- Open the current file in a new zellij pane running $EDITOR (nvim). No-op
-- outside zellij.
if vim.env.ZELLIJ then
  vim.keymap.set("n", "<leader>op", function()
    local file = vim.fn.expand("%:p")
    if file == "" then
      vim.notify("No file to open", vim.log.levels.Warn)
      return
    end
    vim.system({ "zellij", "action", "edit", file })
  end, { desc = "Open file in new zellij pane" })
end

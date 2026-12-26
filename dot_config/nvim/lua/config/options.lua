-- Options are automatically loaded before lazy.nvim startup
-- Default options that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/options.lua
-- Add any additional options here

-- Use ty (Astral) as the Python language server instead of pyright.
-- Read by lazyvim.plugins.extras.lang.python when the spec is evaluated;
-- options.lua loads before lazy.setup(), which is what makes this work.
vim.g.lazyvim_python_lsp = "ty"

-- Pi agents edit files while they are open in nvim; swap files only produce
-- hit-enter dialogs in that workflow. Autoread is on by default in LazyVim.
vim.opt.swapfile = false

-- Personal plugin overrides. Extras (python/rust/json/yaml/toml) are imported
-- in config/lazy.lua.

return {
  -- Prefer system binaries over Mason-managed duplicates. $HOME is shared
  -- between the host and the devel toolbox, so Mason packages installed from
  -- one side can break on the other (glibc drift); rustup / uv tool / cargo
  -- binaries in $HOME are already the single source of truth.
  -- Remaining Mason installs: jsonls, yamlls, taplo, codelldb.
  {
    "neovim/nvim-lspconfig",
    opts = function(_, opts)
      opts.servers = opts.servers or {}
      -- ty (Python) and ruff are installed via uv tool in ~/.local/bin
      for _, server in ipairs({ "ty", "ruff" }) do
        opts.servers[server] = opts.servers[server] or {}
        opts.servers[server].mason = false
      end
      -- jsonls: npm -g --prefix ~/.local vscode-langservers-extracted
      -- (Mason's json-lsp package was flaky on this host)
      opts.servers.jsonls = {
        mason = false,
        cmd = { "vscode-json-language-server", "--stdio" },
      }
      -- panache: Markdown/Quarto language server + linter (~/.cargo/bin).
      -- Chosen over LazyVim's markdown extra (prettier/markdownlint via npm).
      opts.servers.panache = {
        mason = false, -- cargo-installed binary on PATH; cmd from lspconfig
        filetypes = { "markdown", "quarto", "rmd" },
      }
    end,
  },

  -- Auto-format on save (vim.g.autoformat is true by default in LazyVim).
  -- json/yaml/toml format via their LSP servers (conform lsp_format=fallback).
  {
    "stevearc/conform.nvim",
    opts = {
      formatters_by_ft = {
        rust = { "rustfmt" }, -- rustup component
        python = { "ruff_fix", "ruff_format" }, -- uv tool install ruff
        markdown = { "panache" }, -- cargo install panache
        ["markdown.mdx"] = { "panache" },
        quarto = { "panache" },
        rmd = { "panache" },
      },
    },
  },

  -- KDL syntax (zellij config)
  {
    "nvim-treesitter/nvim-treesitter",
    opts = { ensure_installed = { "kdl" } },
  },

  -- Alt-hjkl: navigate nvim splits, falling out into zellij panes at the
  -- edges. Nvim-side only — no zellij config required (zellij's own bindings
  -- still work in non-nvim panes).
  {
    "swaits/zellij-nav.nvim",
    event = "VeryLazy",
    keys = {
      { "<A-h>", "<cmd>ZellijNavigateLeftTab<cr>", desc = "Navigate left (nvim→zellij)", silent = true, noremap = true },
      { "<A-j>", "<cmd>ZellijNavigateDown<cr>", desc = "Navigate down (nvim→zellij)", silent = true, noremap = true },
      { "<A-k>", "<cmd>ZellijNavigateUp<cr>", desc = "Navigate up (nvim→zellij)", silent = true, noremap = true },
      { "<A-l>", "<cmd>ZellijNavigateRightTab<cr>", desc = "Navigate right (nvim→zellij)", silent = true, noremap = true },
    },
  },
}

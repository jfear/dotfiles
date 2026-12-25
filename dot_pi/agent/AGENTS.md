# Global agent notes

## Repository directories

- `~/Sources` — third-party tools and reference repositories. Treat these repositories as **read-only**: never edit, commit, or push inside them. Keep subdirectories as single-commit shallow clones: create them with `~/Sources/shallow-clone <owner/repo|url>` and update them with `~/Sources/pull-all`. `~/Sources/index.json` catalogs them; read it before browsing. During research or exploration, if a third-party repository would be useful, shallow-clone it into `~/Sources` and add an entry to `~/Sources/index.json`.
- `~/Projects` — the owner's active projects. Most are git-versioned, but git is not required. `~/Projects/index.json` catalogs them; read it before browsing or creating projects, and update it when a project is added or its scope or entry points change.

Use the `maintaining-repo-index` skill when looking up, checking, or updating either `index.json` catalog.

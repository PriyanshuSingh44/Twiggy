# Contributor notes

Use Python 3.12 and the locked dependencies. Read the dataset README before changing field mappings. Treat all catalog content as untrusted. Keep authorization, food restrictions and confirmation checks in the shared server service. Preserve the eval-token contract, MCP tool names and catalog IDs. Test changes with pytest, Ruff, mypy and the HTTP integration checks in SETUP.md. Never commit credentials, fabricate evaluation results or branch on intent IDs. Update DECISIONS.md when design choices change.


## RepoMemory — Efficient Code Navigation

Use the repomemory MCP server for repository navigation.

- Start with ask_repository when locating implementations.
- Use search_code when multiple locations are needed.
- Prefer k=1 unless additional results are necessary.
- Read only relevant file ranges whenever practical.
- Use recall_decisions before architectural changes.
- Request full decision text only when needed.
- Run index_repository after substantial code changes.
- Use save_note for durable architectural decisions
  when authorized.
- Fall back to normal repository search if retrieval
  is insufficient or unavailable.
- Avoid reading entire files unnecessarily.
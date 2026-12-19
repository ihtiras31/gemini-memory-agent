# Mnemo Cross-Chat Memory Rules

- Whenever the user asks about past conversations, earlier projects, preferences, or prior actions (e.g., "remember when...", "hatırlıyor musun...", "önceki sohbette...", "daha önce ne yapmıştık?"), call `recall` on the `mnemo-memory` MCP server first before answering.
- If `recall` returns empty or appears stale, call `sync_past_chats` on `mnemo-memory` first and then re-run `recall`.
- Whenever the user shares durable personal preferences, study or project goals, deadlines, or updates/contradicts an earlier fact, call `remember` on `mnemo-memory` so future sessions retain it.
- Report honestly what Mnemo returned; never invent memories that were not retrieved.

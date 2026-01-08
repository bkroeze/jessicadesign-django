# Agent Instructions

This project uses a CLI ticket system for task management. Run `tk help` when you need to use it.

## Integrating with Ticketing system (dependency-aware task planning)

Typical flow (agents)
1) **Pick ready work**
   - `tk ready` → choose one item (highest priority, no blockers)
2) **Work and update**
   - `tk add-note jd-123 "progress notes, including sub-tickets opened"`
   - Reply in-thread with progress and attach artifacts/images; keep the discussion in one thread per issue id
3) **Complete and release**
   - Add notes to AGENTS.md in the "Progress" section.
   - `tk close jd-123`

### Best Practices

- Check `tk ready` at session start to find available work
- Update status as you work (in_progress → closed)
- Create new issues with `tk create` when you discover tasks
- Use descriptive titles and set appropriate priority/type

# Progress

Agent notes go here, regarding architectural patterns learned and explicit "remember this" requests during user interaction. Be extremely terse, optimized for AI token usage and ease of agent interpretation for future sessions.
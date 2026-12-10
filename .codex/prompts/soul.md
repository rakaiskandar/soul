---
description: Load project rules, procedures, and shared findings from Soul.
---

Use the Soul MCP server for this request.
For status, inspect the soul://anchors resource or run soul stats.
For a task, call get_task_context with the request, its project-relative target path
if known, and a token budget of 1000. Follow the returned rules and ordered steps.
Use dispatch_subtask before delegating and reuse its findings. Record verified
findings, failed attempts, and significant decisions in the shared graph.
If Soul reports a circuit breaker, change strategy before attempting the action again.
If the graph is missing, run soul init from the repository root.

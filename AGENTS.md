<!-- soul:begin -->
# Soul agent bootstrap

Soul stores this repository's rules, procedures, and shared agent findings in
`.soul/graph.rl`.

## Turn 1

- Call Soul's `get_task_context` with the user's intent.
- Include the project-relative target path when known and start with a 1,000-token budget.
- Follow the applicable rules and selected procedure.
- Use the returned findings to avoid repeating repository scans.
- Read source files as needed for the task. Load skill documents through Soul on demand.
- If the graph is missing, run `soul init`. Use `soul query "<intent>"` without MCP.

## Delegation and verification

- Use `dispatch_subtask` to obtain a persona's lens and scoped context.
- Save evidence with `record_finding` and choices with `record_decision`.
- Log failed actions with `log_failed_attempt`. Change strategy when it trips the circuit breaker.
- Run focused verification before completing the task.

Use `/soul` for graph-guided work or `soul stats` for a quick graph summary.
<!-- soul:end -->

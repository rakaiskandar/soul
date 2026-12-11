# ADR 003: Compare Codex runs with and without Soul

Status: Deferred. The `benchmark/` workspaces and `eval/` runners have been removed from this checkout. The design below is retained for a future benchmark; it is not currently runnable.

## Context

The former scripted FastAPI benchmark measured the size of a Markdown corpus, Soul's returned context, and simulated coordination. We also need to see whether a real coding agent solves the same change with fewer model input tokens. The two runs must start from identical code and have the same acceptance criteria.

## Proposed future decision

Keep two runnable copies under `benchmark/`. The baseline uses normal Markdown discovery. The second copy points Codex at a freshly initialized Soul MCP server and asks it to retrieve task context before editing, with an 800-token retrieval budget. Both copies contain the same application, repository instructions, architecture notes, skills, and public tests.

Use a procedural Three.js lunar rover as the shared task. Both arms start with the same model factory, rendering stage, and controls. The agent builds the vehicle and completes the interactions. Grade model structure and behavior with shared checks outside the workspaces, and capture matching desktop and mobile views for visual review.

## Manual run design (deferred)

1. Prepare fresh copies outside the Soul checkout so Codex does not inherit the parent project's bootstrap. Install the same locked npm dependencies in both copies. Compile only the Soul copy into a local graph.
2. Use the same available model, explicit reasoning effort, permissions, and test command for both runs. Record the actual model identifier and Codex version.
3. Start a fresh Codex session for each copy. Give both agents the same issue. The Soul run adds only the MCP configuration and the instruction to fetch bounded context first.
4. Save each `codex exec --json` stream. Confirm a successful Soul context call in the treatment trace and run the same acceptance tests against both patched workspaces.
5. Report passed acceptance checks, visual rubric scores, elapsed Codex wall time, and model-reported input, cached input, and output tokens per run. Report Soul's retrieval limit separately. Repeat with fresh copies and alternate run order before drawing a general conclusion.

The scripted retrieval runner was removed with the benchmark folders. Any future retrieval-only experiment should report its payload measurements separately from a live agent comparison.

## Alternatives

- A single working copy reset between runs would use less disk space. Two separate copies keep edits, sessions, and graph state apart.
- Loading every Markdown file into the baseline would exaggerate the difference for agents that normally discover relevant instructions on demand.
- Using the local tokenizer alone would measure the Soul response but omit the model's prompts, cached input, tool responses, and subsequent turns.

## Consequences

The comparison measures task correctness, visual quality, agent time, and model-reported usage under the same conditions. Automated checks establish the model's behavior. Screenshots support human review of proportions, materials, detail, and framing. The 800-token setting bounds only the retrieval response. Live runs require access to the selected model and consume Codex usage.

[Codex non-interactive mode and JSON usage events](https://learn.chatgpt.com/docs/non-interactive-mode)

# Soul graph report

- Nodes: 392
- Relationships: 473
- Compiled Markdown: 10,647 tokens
- Pinned anchors: 137 tokens
- Routed context for `implement feature and verify test`: 1,088 tokens
- Routed context difference: +9,559 tokens saved (+89.78%)

Counts use cl100k_base over each complete payload.

## Active rules

- **global** · `minimal-diffs` · Make surgical edits. Preserve unrelated files, formatting, and lockfiles unless the task explicitly requires changing them. Follow existing interfaces and conventions.
- **global** · `never-guess-twice` · Record the action signature and error when an attempt fails. Check prior failures before retrying. When the circuit breaker trips, gather new evidence and change strategy.
- **global** · `repository-boundaries` · Follow repository and directory rules. Use the project's established tools, build and verification workflows, and interfaces. Confirm unfamiliar commands against repository evidence.
- **global** · `verify-before-done` · Run a relevant real verification command before declaring completion. Record the command and its outcome, and describe any verification that remains blocked.
- **benchmark/baseline** · `rule-6760c09d1208718e00867201` · Build procedural Three.js meshes in local modules. Use the installed packages and no runtime network assets.
- **benchmark/baseline** · `rule-b87b5e24f6e08bf07d8e1285` · Keep the benchmark DOM controls, model factory, and read-only viewer probe compatible with the existing contract.
- **benchmark/baseline** · `rule-d290617f956282365487a19c` · Keep geometry and materials in the model layer. The viewer owns camera controls, rendering, resize, and animation.
- **benchmark/baseline** · `rule-d50adca3c46fded06cde3743` · Run `npm test` and `npm run build` from the project root.
- **benchmark/with-soul** · `rule-3c6032e36f7fecbf168b3b6e` · Build procedural Three.js meshes in local modules. Use the installed packages and no runtime network assets.
- **benchmark/with-soul** · `rule-85eb51de6831beaf48612896` · Run `npm test` and `npm run build` from the project root.
- **benchmark/with-soul** · `rule-9a69757910e6d27d28eb3a3b` · Keep the benchmark DOM controls, model factory, and read-only viewer probe compatible with the existing contract.
- **benchmark/with-soul** · `rule-a5870a239f717cfccfb11add` · Keep geometry and materials in the model layer. The viewer owns camera controls, rendering, resize, and animation.
- **eval/fixtures/flat-markdown** · `rule-0d7c72d411273e045c7c39d8` · Preserve public inventory response keys and status codes unless the task explicitly requires a contract change.
- **eval/fixtures/flat-markdown** · `rule-3d1b573d95aab951874be08d` · Record repeated verification failures and choose a new strategy before a third execution of the same action.
- **eval/fixtures/flat-markdown** · `rule-6a0911ab80e6b73a326728a6` · Verify route behavior with FastAPI TestClient. Record the method, request, status code, and representative response.
- **eval/fixtures/flat-markdown** · `rule-8a97dd9231ca1b42dd6ea6fa` · Keep the in-memory fixture deterministic and the change focused on the requested behavior.

## Matched skills

- **feature-build** · builtin
- **verify-proof** · builtin
- **feature-discovery** · builtin

## Graph inventory

| Label | Nodes |
|---|---:|
| Directory | 23 |
| DocSection | 35 |
| Document | 8 |
| File | 44 |
| Finding | 1 |
| Persona | 5 |
| Project | 1 |
| Skill | 7 |
| SoulRule | 40 |
| Source | 16 |
| Step | 19 |
| SubTask | 1 |
| Symbol | 180 |
| TechStack | 12 |

| Type | Relationships |
|---|---:|
| COMPILED_AS | 24 |
| CONTAINS | 67 |
| DECLARES | 79 |
| DEFINES | 180 |
| ENFORCES | 19 |
| GOVERNED_BY | 16 |
| HAS_SECTION | 35 |
| HAS_STEP | 19 |
| INHERITS | 20 |
| PRODUCED | 1 |
| USES_PERSONA | 1 |
| USES_TECH | 12 |

# ADR 001: Keep Soul's starter rules and skills stack-neutral

Status: Accepted

## Context

Soul serves repositories with different languages, tools, and conventions. Some repositories have several manifests or no supported manifest. A coding agent still needs scoped instructions and a verification workflow in each case. Soul itself runs on Python. A repository using Soul can use any language.

## Decision

Keep the four starter rules and four core engineering skills available in every graph. They tell agents to follow repository instructions, the existing build and verification workflow, and established interfaces. Starter steps leave tool and command selection to the project. Lifecycle procedures such as feature discovery, architecture decisions, and release readiness are intent-routed and appear only when relevant. Repositories can add optional procedures as `SKILL.md` files in supported agent folders.

Use explicit repository evidence to refine skill selection. Soul recognizes dependency names from `pyproject.toml`, `package.json`, and `Cargo.toml`. It also recognizes root markers for Go, Ruby/Bundler, PHP/Composer, Maven, Gradle, Swift, Elixir/Mix, and Dart. These additional markers identify a language or build tool. Soul does not read their dependencies or infer a framework from them.

Represent the detected stack with `Project` to `TechStack` relationships. A tagged skill declares its supported stack with `APPLIES_TO` relationships and is eligible when at least one tag matches. A skill with no tags is eligible by intent alone. A repository without recognized stack evidence can still use the starter skills and automatically discovered untagged skills.

## Alternatives considered

- Framework-specific starters would offer ready-to-run commands for selected stacks. They would require maintaining separate procedures and choosing which frameworks to cover.
- Removing stack filtering would simplify routing. Agents could then receive instructions written for unrelated toolchains.
- Inferring the stack from source contents would cover more projects. Manifest and marker detection keeps initialization predictable and limits inference to explicit repository evidence.

## Consequences

Adding a supported marker can change which tagged skills are eligible. Where a marker establishes only a build tool, such as Maven or Gradle, a skill can tag that tool. Synchronization on the first MCP request, CLI query, or explicit `soul init .` compiles skills. Normal CLI and MCP operations treat seeded rules as immutable.

"""Starter engineering rules and procedures."""

PREVIOUS_REPOSITORY_BOUNDARIES = "Respect repository and directory rules and the stack detected in manifests. Use the project's package manager, supported runtimes, and established application interfaces."

RULES = {
    "minimal-diffs": ("change", "Make surgical edits. Preserve unrelated files, formatting, and lockfiles unless the task explicitly requires changing them. Follow existing interfaces and conventions."),
    "verify-before-done": ("verification", "Run a relevant real verification command before declaring completion. Record the command and its outcome, and describe any verification that remains blocked."),
    "never-guess-twice": ("retry", "Record the action signature and error when an attempt fails. Check prior failures before retrying. When the circuit breaker trips, gather new evidence and change strategy."),
    "repository-boundaries": ("stack", "Follow repository and directory rules. Use the project's established tools, build and verification workflows, and interfaces. Confirm unfamiliar commands against repository evidence."),
}

PERSONAS = {
    "Orchestrator": ("Define scope, dispatch bounded work, and reconcile recorded evidence.", ["dispatch", "read", "record"]),
    "Coder": ("Implement the smallest verified change inside the assigned scope.", ["read", "edit", "test", "record"]),
    "Explorer": ("Reuse findings, map relevant entry points, and record evidence.", ["read", "search", "record"]),
    "Tester": ("Exercise the affected behavior and record commands and results.", ["read", "test", "record"]),
    "Reviewer": ("Evaluate correctness, compatibility, and recorded verification.", ["read", "search", "test", "record"]),
}

SKILLS = {
    "feature-build": ("implement add feature endpoint create capability", [
        ("Trace the existing entry point and identify the smallest extension.", "search", "minimal-diffs"),
        ("Use the repository's interfaces and follow its documented or configured workflow.", "edit", "repository-boundaries"),
        ("Run focused verification and record the result.", "test", "verify-before-done"),
    ]),
    "bug-fix": ("fix bug defect error regression failure", [
        ("Reproduce the failure and capture the command, input, and result.", "test", "never-guess-twice"),
        ("Identify the root cause and apply a minimal fix.", "edit", "minimal-diffs"),
        ("Rerun the reproduction and related checks.", "test", "verify-before-done"),
    ]),
    "blast-radius": ("review impact dependency callers refactor scope", [
        ("Find direct callers, shared interfaces, and scoped rules.", "search", "repository-boundaries"),
        ("Record compatibility risks and the affected paths.", "record", "minimal-diffs"),
    ]),
    "verify-proof": ("verify test proof lint validation check", [
        ("Select checks that exercise the changed behavior.", "test", "verify-before-done"),
        ("Record the exact commands and outcomes, including any failures.", "record", "never-guess-twice"),
    ]),
    "feature-discovery": ("brainstorm discovery explore feature idea requirements product scope acceptance criteria", [
        ("Clarify the user problem, constraints, and evidence before proposing a solution.", "ask", "repository-boundaries"),
        ("Compare a small set of viable approaches, tradeoffs, risks, and acceptance criteria.", "plan", "minimal-diffs"),
        ("Record the agreed direction and unresolved questions; write an ADR when the choice changes architecture.", "record", "verify-before-done"),
    ]),
    "architecture-decision": ("architecture decision adr design tradeoff choose alternative document rationale", [
        ("State the context and constraints that require a decision.", "search", "repository-boundaries"),
        ("Compare realistic alternatives and their costs, risks, and reversibility.", "plan", "minimal-diffs"),
        ("Record the chosen option, rationale, rejected alternatives, and expected consequences.", "record", "verify-before-done"),
    ]),
    "release-readiness": ("release ship publish deploy version changelog release notes", [
        ("Inspect release instructions, changed files, versioning policy, and required changelog updates.", "search", "repository-boundaries"),
        ("Run the documented release checks and record exact commands and outcomes.", "test", "verify-before-done"),
        ("Summarize the release contents and remaining risks; get required approval before publishing or deploying.", "record", "minimal-diffs"),
    ]),
}

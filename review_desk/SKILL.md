---
name: review-desk
description: >-
  Standalone pre-push and pre-PR code review and repair loop combining a 3-arm
  multi-model tournament (static analysis and independent general review +
  adversarial state-machine/concurrency/security critic +
  architecture/surgical-necessity/test-adequacy critic with peer cross-grading
  and Borda synthesis), mechanical citation verification, and bounded
  fix-and-verify passes. Use before pushing a branch or opening a PR
  ("/review-desk", "pre-push review", "review before PR", "full review", "catch
  everything before pushing"). Supports fix mode (default), --report-only, and
  --fast.
---

# Skill: Review Desk (`review-desk`)

Standalone pre-push and pre-PR multi-arm code review loop for local Git
workspace changes, feature branches, or pull requests. Catches the
architectural, state-machine, rollout-skew, config-consistency, security, and
test-adequacy defects that standard linters and single-pass reviews miss before
code goes out for review.

## Bundled Deep Checklists

Keep both checklists in lockstep with this skill under `references/`:

-   **Arm B Checklist (Adversarial, State-Machine & End-to-End Logic Checks):**
    [references/arm_b_deep_checks.md](references/arm_b_deep_checks.md)
-   **Arm C Checklist (Architecture, Surgical Necessity & Test-Adequacy Checks):**
    [references/arm_c_audit_checks.md](references/arm_c_audit_checks.md)

## Modes & Flags

-   **Default (Fix + Verify Loop):** Runs up to `MAX_ITERATIONS = 2` passes (set
    `MAX_ITERATIONS = 3` if the user asks for extra passes), applies verified
    `INTRODUCED` fixes in priority order, runs targeted tests and local
    format/lint gates, and re-verifies.
-   **`--report-only` (or *"just review, don't edit"*):** Strictly read-only.
    Produces the ranked findings table and detailed report without editing
    workspace files.
-   **`--fast` or `TINY` Fast-Path (`< 30` modified LoC across code/configs, or
    pure prose/comments/markdown-only changes, excluding executable prompt/skill
    markdown such as `SKILL.md`, `*_prompt.md`, `rules/*.md`, and `.md` files
    loaded at runtime or by tests):** Runs Arm A plus a single direct audit
    against `references/arm_b_deep_checks.md` and
    `references/arm_c_audit_checks.md` without spawning multi-round subagents
    (including on follow-up iterations).

--------------------------------------------------------------------------------

## Protocol

### Step 0: Initialize, Scope Diff & Prime Context

1.  **Initialize Loop State:** Set `iteration = 1` and `MAX_ITERATIONS = 2` (or
    `1` when `--report-only`, or user-specified cap).
2.  **Inspect Active Workspace Changes (Including Untracked Files, Branches &
    PRs):**
    -   **Dirty working tree:** Run `git status --porcelain` and
        `git diff --stat`. Count untracked (`??`) files' line counts via `wc -l`
        toward modified LoC and include their paths in the review scope.
    -   **Clean working tree on a feature branch:** Fall back to the branch diff
        against its base:
        `git diff $(git merge-base HEAD main)..HEAD --stat` (or
        `git diff @{u}...HEAD --stat` / `git diff HEAD~1..HEAD --stat` when
        `main` is not the base branch), and read the commit message(s) with
        `git log -1 --pretty=%B` (or `git log --reverse $(git merge-base HEAD main)..HEAD --pretty=format:"%h %s%n%b"`).
    -   **Pull request target:** When asked to review a specific PR, fetch the
        diff via `gh pr diff <num>` and open threads via
        `gh pr view <num> --comments` to avoid duplicating existing feedback.
    -   If neither the working tree, the active branch, nor a target PR has
        changes, stop and tell the user.
    -   List touched languages and domains (TypeScript/React/Angular,
        Kotlin/Java, Python, C++, Go, Rust, Protobuf/OpenAPI, feature flags,
        Docker/Kubernetes/CI configs, package manifests, or executable
        prompt/skill markdown).
3.  **Prime Local Conventions & Companion Changes:**
    -   Read ancestor `AGENTS.md`, `CLAUDE.md`, `README.md`, `ARCHITECTURE.md`,
        `.cursorrules`, and any active spec/ADR docs (`docs/adr/*.md`,
        `docs/design/`, `specs/`, `rfcs/`) in the modified packages.
    -   If the commit or PR description cites companion or stacked PRs/branches
        (`#<id>`, PR URLs, or base branches), inspect their interfaces via
        `gh pr diff <id>` or `git diff <branch>` so Arms B and C can verify
        cross-PR rollout order and client/server parity.
4.  **Choose Execution Path:**
    -   If `--fast` is set, or total modified LoC `< 30`, or changes are pure
        prose/docs/comments-only (excluding `SKILL.md`, `*_prompt.md`,
        `rules/*.md`, and `.md` files loaded at runtime or by tests): use the
        **`TINY` Fast-Path** (run Arm A plus a direct line-by-line audit against
        the Arm B and Arm C checklists, then jump to Step 4).
    -   Otherwise (`STANDARD / HIGH-RISK`): execute the **3-Round Cross-Family
        Tournament** (Steps 1 to 3).

### Step 1: Round 1 (3-Arm Parallel Discovery)

Dispatch all three arms **in parallel** when the host harness supports
concurrent subagents. Prefer routing Arm B and Arm C to **distinct model
families** (for example, one strong reasoning family on Arm B and a different
frontier model family on Arm C) so correlated blind spots cancel out; if only
one model family is available, still run Arm B and Arm C as separate, fresh
subagents with isolated contexts and distinct checklists.

| Host Harness | Parallel Subagent Dispatch | Fallback When Unavailable |
| :--- | :--- | :--- |
| **Antigravity / Gemini CLI** | Native parallel subagent dispatch (route Arm B and Arm C to distinct models when supported) | Run Arms A, B, and C sequentially in clean passes |
| **Claude Code** | Parallel `Task(...)` calls (`general-purpose` / `Explore` agents, distinct checklists per arm) | Run Arms A, B, and C sequentially in clean passes |
| **OpenCode** | Parallel `@general` / `@explore` subagents | Run Arms A, B, and C sequentially in clean passes |
| **Codex** | Parallel `worker` / `explorer` subagents | Run Arms A, B, and C sequentially in clean passes |
| **Single-Agent / CLI** | No native subagents; run Arm A tools first, then execute Arm B and Arm C as strict, separate checklist passes without reusing prior conclusions | N/A |

Launch all three arms:

1.  **Arm A (Deterministic Static Checks & General First-Pass Reviewer):**
    -   Run configured repository linters and type-checkers on modified files
        (skip tools not installed or configured in the repo):
        -   **Python:** `ruff check`, `ruff format --check`, `mypy` / `pyright`
        -   **TypeScript / JavaScript:** `eslint`, `tsc --noEmit`,
            `prettier --check`
        -   **Rust:** `cargo clippy --all-targets`, `cargo fmt --check`
        -   **Go:** `golangci-lint run`, `go vet ./...`
        -   **C / C++:** `clang-tidy`, `clang-format --dry-run -Werror`
    -   Run an independent general-purpose reviewer pass via a fresh read-only
        reviewer subagent evaluating correctness, edge cases, security, and
        readability.
    -   Record any failed tool checks cleanly without fabricating findings.

2.  **Arm B (Adversarial, State-Machine & End-to-End Logic Critic):**
    -   Spawn an isolated read-only reviewer subagent (Model Family 1 when
        cross-family routing is available).
    -   Pass `references/arm_b_deep_checks.md` and the full changed-file list
        (including untracked `??` files). Instruct Arm B to trace beyond the
        diff into callers, callees, validators, sibling repositories/fakes, and
        cited companion PRs for state-machine races, optimistic UI
        partial-payload loss, stale retry and collapsed-UI anchoring bugs,
        production-DB vs. in-memory fake parity, lease ordering, dual-purpose
        flag reuse, silent error swallowing / empty-success exits, validator
        field mismatches, regex boundary clipping, merge-resurrected dead code,
        cache-key and token-audience security scoping, non-owner redaction,
        feature-flag visibility, container image pin skew, and bundler/minifier
        property-mangling traps.

3.  **Arm C (Architecture, Surgical Necessity & Test-Adequacy Critic):**
    -   Spawn an isolated read-only reviewer subagent (Model Family 2 when
        cross-family routing is available).
    -   Pass `references/arm_c_audit_checks.md`, loaded `AGENTS.md`/`CLAUDE.md`
        rules and ADRs, and the commit/PR description. Instruct Arm C to audit
        per-hunk surgical necessity (churn, dead vars/imports, YAGNI, widened
        visibility), off-diff and companion-PR intermediate rollout skew,
        claims-vs-code/docs/comment contradictions, cross-field config and
        manifest consistency, language idioms, and test anti-patterns (Mock
        Echo, Happy-Path Only, Mirror Tests).

**Required Output Contract for Arms B & C:** Every candidate finding MUST
include:

1.  `file_path` (repo-relative) and 1-based `line_number`
2.  `severity`: `MUST FIX` | `SHOULD FIX` | `NIT`
3.  `category` (for example: `state-machine`, `concurrency`, `security`,
    `config-pin`, `necessity`, `rollout-skew`, `test-gap`, `idiom`, `pr-desc`)
4.  **Verbatim code quote** verified directly on disk
5.  **Diff attribution**: `INTRODUCED` (new or modified by diff) vs.
    `PRE-EXISTING`
6.  **Concrete failure scenario** (how it breaks in production or CI) and
    **minimal fix**

### Step 2: Round 2 (Peer Cross-Grading & Adversarial Falsification)

-   **`0`-Finding Fast-Path:** If Arms A, B, and C all return `0` candidate
    findings, skip Steps 2 and 3 and proceed to Step 4 (Preflight Gates) then
    Step 5.
-   **`>= 1` Candidate Findings:** Bundle `Response A`, `Response B`, and
    `Response C` and deliver them in parallel to both the **Arm B** and
    **Arm C** reviewers (telling each which response is its own; if running
    single-agent without persistent subagents, run an explicit falsification
    pass against disk for every candidate).
-   Instruct each reviewer to:
    1.  Cross-examine every finding in the *other* responses against the actual
        files on disk.
    2.  Actively **falsify** false positives, misattributed pre-existing
        baseline code, out-of-diff noise, speculative style nits, or suggestions
        contradicting loaded `AGENTS.md`/`CLAUDE.md`/ADRs, marking every finding
        `KEEP` or `FALSIFIED` with a 1-line proof.
    3.  End with a **Round 2 Scorecard Table** assigning each response a letter
        grade (`A` to `F`), a `1-100` score, and a peer rank (excluding
        self-votes) for Borda point calculation.

### Step 3: Round 3 (Borda Synthesis, Mechanical Citation Gate & Description Audit)

1.  Compute **mean peer Borda points** and **mean peer `1-100` score** from the
    Round 2 scorecards (normalizing by peer ballot count: Arm A receives 2 peer
    ballots; Arms B and C each receive 1).
2.  Merge all peer-verified `KEEP` findings across Arms A, B, and C. Never
    discard a unique verified `KEEP` defect just because its arm ranked 3rd; use
    the Borda winner to resolve conflicting formulations within the same
    cluster.
    -   **Arm A 1-1 Split Tie-Break:** When Arm B and Arm C split (`KEEP` vs.
        `FALSIFIED`) on an Arm A finding, verify both 1-line proofs directly
        against the file on disk to break the tie.
3.  **Mechanical Citation & Attribution Gate (ALL Arms: A, B, and C):** Before
    any finding enters Step 4, verify on disk that:
    -   `file_path` exists and `line_number` is in bounds.
    -   For modified files, `line_number` is within `±25` lines of a modified
        diff hunk (newly added or untracked files and PR/commit-level
        description notes are exempt from the hunk-distance filter).
    -   Quoted code and backticked identifiers actually appear in the file.
    -   `INTRODUCED` vs. `PRE-EXISTING` attribution matches the diff against
        base.
    -   Spec/ADR precedence holds: drop any finding that contradicts an explicit
        decision in a loaded spec or ADR (`skipped_spec_adr_precedence`).
4.  Cluster overlapping findings by `(file_path, ±10 lines)` and rank by:
    -   `MUST FIX` (`P0`-`P1`) > `SHOULD FIX` (`P2`) > `NIT` (`P3`)
    -   Secondary sort: `(1) Defect Validity`, `(2) Actionability`,
        `(3) Signal-to-Noise`.
5.  **Cold-Reader Commit / PR Description Check** (when a branch commit or PR
    description exists):
    -   Verify the opening 1 to 2 sentences state the **user-visible behavior or
        symptom** in plain English (not a wall of internal file paths, symbols,
        and metric keys).
    -   Verify rollout notes, issue references, and companion PR dependencies
        match the actual diff.

### Step 4: Apply Verified `INTRODUCED` Fixes, Run Preflight Gates & Re-Verify

*(Skip edits in `--report-only` mode; still report which preflight gates should
be run before pushing.)*

1.  **Apply Verified `INTRODUCED` Fixes in Priority Order:**
    -   Auto-apply **only `INTRODUCED`** `MUST FIX` and `SHOULD FIX` findings
        (even on the final iteration). Never auto-edit `PRE-EXISTING` baseline
        code; record `PRE-EXISTING` findings under **Unapplied / Follow-Up
        Items** so fix mode never injects drive-by churn.
    -   Apply `NIT` items only when clearly worthwhile and low-churn.
    -   Follow priority order (`MUST FIX` and structural fixes first) so style
        nits on rewritten code are not wasted.
    -   Check incoming findings against previously reverted fixes; never
        re-attempt a reverted fix without a distinct viable strategy.
    -   For surgical necessity findings (accidental formatting churn, unused
        imports, leftover debug logs, unrequested drive-by edits), revert or
        clean those hunks cleanly.
2.  **Run Local Preflight Gates:**
    -   **Targeted Tests & Config Builds:** Run affected tests with the
        repository's test runner (`pytest <tests>`, `pnpm test`, `npm test`,
        `cargo test`, `go test ./...`, etc.; prefer targeted tests over slow
        full-repo suites when scoped tests exist). If schemas, migrations,
        feature-flag configs, or container definitions were touched, run the
        matching validation or build command before pushing.
    -   **Format, Lint & Dependency Hygiene:** Run the repository's configured
        formatter, linter, type-checker, and manifest/lockfile checks.
    -   If a fix causes a test regression directly implicating the edit that
        cannot be resolved cleanly, revert that specific edit
        (`git checkout -- <file>` or surgical revert) and log it under
        **Unapplied Findings** with the verification failure reason.
3.  **Loop Continuation:**
    -   If `--fast` is active: do **not** spawn Verifier subagents or a
        multi-round tournament on follow-up passes; run at most one direct
        re-check after fixes and proceed to Step 5.
    -   Otherwise, if `iteration < MAX_ITERATIONS` and net actionable fixes were
        applied: increment `iteration` and run a verification pass:
        -   If only localized fixes were applied (`< 30` newly changed LoC), run
            Arm A plus a single Verifier subagent on the newly edited hunks.
        -   If large structural fixes were applied (`>= 30` newly changed LoC),
            run another full Round 1 to 3 pass.
    -   If `iteration >= MAX_ITERATIONS` or `0` actionable findings remain:
        proceed to Step 5.

### Step 5: Consolidate Report & Detailed Artifact

1.  **Write Detailed Report:** Write `review_desk_details.md` in the session's
    artifact/scratch directory (or `/tmp/review_desk_details.md` so untracked
    report files are never accidentally committed to the repository) containing:
    -   Per-iteration Arm A / B / C raw findings
    -   Round 2 peer cross-grading proofs (`KEEP` vs. `FALSIFIED`) and Borda
        scorecard
    -   Detailed fix explanations (files edited, verification commands run)
    -   Unapplied / `PRE-EXISTING` follow-up items with concrete rationale
2.  **Output Concise Chat Summary** (link the report without re-dumping raw
    prose, and render the structured tables directly in chat):
    -   **Verdict:** `READY TO PUSH` or `NEEDS ATTENTION`
    -   **Tournament Summary Table:** Iteration, Arm A / B / C raw counts, Round
        2 kept vs. falsified, fixes applied, remaining.
    -   **Findings & Fixes Table:**
        `File:Line | Severity | Arm(s) | Summary | Status`
    -   **Preflight Gates:** Tests, config/schema builds (if applicable),
        format/lint/type-checks, commit/PR description check.
    -   **Unapplied / Follow-Up Items** (if any).

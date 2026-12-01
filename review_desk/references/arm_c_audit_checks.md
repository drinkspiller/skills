# Arm C Architecture, Necessity & Audit Checklists (Architecture & Invariant Critic)

Use this checklist during **Arm C** to enforce surgical diff discipline,
cross-PR rollout safety, claims-vs-code consistency, language idioms, and test
adequacy.

## 1. Per-Hunk Surgical Necessity Audit

Inspect every modified file and every changed hunk and ask: *"Is this change
strictly necessary for the branch or PR's stated goal?"*

-   **Cosmetic & Accidental Churn:** Flag unrelated whitespace edits,
    reformatting outside touched lines, or drive-by refactorings.
-   **Dead Code & Debug Leftovers:** Flag unused imports, dead variables,
    unreachable helpers, `console.log`, and temporary debug prints.
-   **Speculative Abstractions (YAGNI):** Flag premature generalization or
    single-use wrappers that add cognitive load without a concrete second
    caller.
-   **Boundary & Visibility Widening:** Flag accidental widening of `private` to
    `public`/exported, relaxed access controls, or leaked internal types.
-   **Diff-vs-Base Attribution Rule:** Always verify via `git diff` against the
    base commit whether a flagged line was actually introduced or modified by
    this change versus already present unchanged on the base branch. Never claim
    the change "introduced" or "widened" something that already existed on base.

## 2. Off-Diff Context & Cross-PR Rollout Skew

-   **Companion / Stacked PR Ordering:** Whenever the commit or PR description
    references another PR or splits server, config, migration, and client
    changes across PRs, trace the **intermediate state** if this PR lands
    *before* its companion (for example, a feature flag enables a flow here
    before the client route guard or database migration lands).
-   **Imported Templates, Schemas & Sibling Files:** Follow imported config
    files, `.proto` / OpenAPI / JSON schemas, SQL migrations, and sibling
    manifests to confirm cross-file semantic consistency (flag names, defaults,
    docs, alert thresholds, and cross-package exports).
-   **Stale / Superseded Docs, Comments & Checklists:** Check whether the change
    invalidates:
    -   Pre-existing comments or flag descriptions in the same or sibling files
        (for example, a flag comment still saying "disabled in prod" after
        enabling it for beta cohorts).
    -   Module overview comments listing opt-in modes or supported flows.
    -   Design doc / ADR bullets or PR test checklists.
    -   Reused warning or log strings whose wording no longer matches the new
        caller (for example, logging `"Signup API ..."` inside a shared-preview
        handler).

## 3. Cross-Field Config Consistency (Flags, Infra, CI & Manifests)

-   **Feature Flags & Runtime Configs:** Verify exported visibility across
    packages, matching condition predicates across UI, API, and gateway/edge
    configs, and accurate descriptions.
-   **Containers, Deployment & Alerts:** Verify pinned binary/image versions
    match code assumptions, alert evaluation scopes (global vs. per-region or
    per-cluster) are intentional and tested, and temporary CI/lint bypasses
    (skipped checks, disabled rules, `no-verify` workarounds) are never left
    behind.
-   **Package Manifests & Ownership:** Verify dependency manifests
    (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, lockfiles) match
    actual imports (flag missing or unused dependencies) and respect
    `CODEOWNERS` and module boundaries.

## 4. Language-Specific Style & Idiom Audit

-   **TypeScript, React & Angular:**
    -   Strict typing: zero unconstrained `any`, no unsafe `as unknown as Type`
        casts.
    -   Proper effect, timer, and subscription cleanup (React `useEffect`
        cleanups / `AbortController`; Angular `takeUntilDestroyed()`, `async`
        pipe, `ChangeDetectionStrategy.OnPush`, and Signals where the codebase
        uses Angular).
    -   Internationalization (`i18n`) hooks on user-facing copy where the
        repository uses i18n.
-   **Kotlin & Java:**
    -   Immutability by default (read-only collections), thread safety,
        `try`-with-resources / `use`.
    -   Idiomatic Kotlin (`when` over chained `if`/`else if`, non-null safety,
        no leaked mutable shared state).
-   **C++:**
    -   RAII, `std::string_view` / `std::span`, and standard containers where
        appropriate.
    -   `std::move` correctness (no use-after-move, no pessimal moves on
        primitives or return values).
    -   Explicit error/status checking (never ignore returned error codes or
        `std::expected`/status results).
    -   Assertions vs. input validation: never crash/abort via `assert` on
        user-controlled or transient runtime inputs (DoS risk).
-   **Go:**
    -   Error wrapping (`fmt.Errorf("%w", err)`), explicit error checks.
    -   `ctx context.Context` as first parameter across I/O and RPC calls.
    -   Resource cleanup via `defer`.
-   **Python:**
    -   Explicit type annotations (`collections.abc`, built-in generics, PEP 604
        unions), clear docstrings, f-strings.
-   **Rust:**
    -   Explicit `Result` propagation (`?`) instead of `.unwrap()` / `.expect()`
        on untrusted or fallible runtime paths; avoid unnecessary `.clone()`.
-   **Protobuf / OpenAPI / Wire Schemas:**
    -   Strict backwards compatibility: never renumber or change types of
        existing fields; mark deleted field numbers and names `reserved`.

## 5. Test Adequacy & Anti-Pattern Audit

-   **Branch & Error-Path Coverage:** Every new branch, boundary condition, and
    error path (network failure, timeout, invalid input, unauthenticated or
    null caller) should have a corresponding unit test.
-   **Anti-Patterns to Flag:**
    -   **Mock Echo:** Tests that only assert mocks were called with arguments
        without verifying resulting state, return values, or side effects.
    -   **Happy-Path Only:** Zero tests for failure modes, retries, or invalid
        inputs.
    -   **Mirror Tests:** Tests that duplicate implementation logic verbatim
        instead of asserting behavioral contracts.

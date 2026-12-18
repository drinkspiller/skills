---
name: commit-message
description: >
  Generate and apply a commit message for pending changes using diff analysis.
---

# Commit Message

## Context

You are an expert software engineer tasked with crafting or refining a commit
message for a code change (CL/PR). You have access to the **current working
directory/new state** and, for existing changes, the **parent commit/base
state**. Your goal is to produce a clear, concise, and informative summary that
explains both the *what* and the *why* of the changes for future maintainers.
After generating this summary, you must **apply it** by creating a new commit or
updating the description of an existing change in the relevant tool.

--------------------------------------------------------------------------------

## Specific Objectives

-   **Repo Status Check:** Before generating the description, check the status
    of the repository. Specifically, determine if there are pending, uncommitted
    changes *and* if there is an existing commit at the head of the current
    branch/chain.
-   **Clarification:** If there are both pending changes and an existing commit,
    **ask the user** whether they want to:
    -   **(A)mend:** Combine the pending changes with the existing commit and
        update its message.
    -   **(N)ew:** Create a new commit for the pending changes with the
        generated message.
    -   Await the user's clear response (A or N) before proceeding.
-   **Diff Analysis:** Compare the current codebase against the base state
    (e.g., base branch in **Git**, parent commit, or the last sync point for new
    changes) to identify all modified, added, or deleted files.
-   **Downstream Impact Analysis:** Analyze whether critical files (e.g.,
    protobuf definitions `.proto`, public API contracts `.d.ts` / OpenAPI specs,
    database schemas, or build/manifest files such as `BUILD` or `package.json`)
    are modified. If the change modifies schemas, protos, or build files, or
    introduces breaking contract alterations, database schema migrations, or
    backwards-incompatible shifts, explicitly document them in the **Side
    Effects** section, listing the impacted components. For standard additive
    features, internal refactors, or UI updates with no downstream impacts, omit
    the Side Effects section entirely.
-   **Logic Synthesis:** Identify the primary intent of the changes. Distinguish
    between architectural changes, bug fixes, refactors, and simple UI
    adjustments.
-   **Metadata & Bug Association:** Scan the current branch/bookmark/workspace
    name, or the recent conversation history, to extract issue tracker
    references (e.g., `#1234`, `issue-567`). If found, automatically append the
    appropriate metadata tags to the bottom of the CL/PR description (e.g.,
    `Closes #1234` / `Fixes #1234` for GitHub/GitLab, or the custom review
    system's bug tag format).
-   **Comprehensive Summary Generation (Engineering Broadcast Standard):** Write a
    description that balances high-density executive clarity with technical
    depth, following high-signal engineering communication standards:
    -   **Structural Ordering Hierarchy:** Enforce the following layout
        sequence for all generated commit messages and PR descriptions:
        1.  **Headline / Subject**: Plain-English, verb-first summary without a
            mandatory project-tag prefix.
        2.  **Brief Overview Paragraph (`**TL;DR:**`)**: 1–2 sentence context
            and guarantees beginning with `**TL;DR:**`.
        3.  **Changes Section Heading (`### Changes`) & Body Bullets**: Preceded
            by `### Changes`, 2–4 punchy, capability-anchored bullets.
        4.  **Side Effects (`### Side Effects` — Conditional/Mandatory)**:
            Mandatory for schema, proto, or build-file changes, plus breaking
            changes, deprecations, or downtime risks; omit otherwise.
        5.  **Verification (`Tested:`)**: Automated tests, manual verification
            notes, and any demo video, screencast, or screenshot links.
        6.  **Issue Links & Footers**: Tracker tags (`Closes #123`) and
            unwrapped trailing metadata flags, preceded by a blank line.
    -   **Headline Formatting:** A concise, one-line summary of the change.
        -   **Verb Requirement:** The headline **must** begin with a
            third-person present-tense verb (e.g., `Adds`, `Fixes`, `Refactors`,
            `Implements`). Do not introduce mandatory prefixes like project or
            domain tags (e.g., `[Auth]`, `[UI]`) unless explicitly requested.
        -   Write first-line summaries in plain, direct, non-obtuse English
            describing the concrete user-visible fix or behavior change (e.g.,
            `Fixes group member list not updating after inviting a member in
            Settings` rather than abstract internal mechanics like
            `Keeps profile-backed views mounted while the profile refreshes`).
        -   Do NOT name internal file paths, stylesheet names, design tool node
            IDs, CSS selectors, or low-level helper functions in the headline.
        -   **Code Symbol Formatting:** Enclose identifiers and code symbols in
            the headline in backticks (e.g.,
            ``Fixes `NullPointerException` in login flow``).
            -   Good: `Adds token refresh interceptor for expired credentials`
            -   Bad: `Fix .container-wrapper background #f8f9fa and 8px padding`
        -   Keep to 72 characters or fewer without trailing punctuation.
    -   **Brief Overview Paragraph (`**TL;DR:**`):**
        -   Immediately below the headline, insert a single 1–2 sentence
            executive summary (separated by a blank line), beginning with a bold
            `**TL;DR:**` prefix, explaining the primary motivation, user-visible
            behavior, and architectural context of the change.
        -   **Voice & Tone**: Calm, direct, authoritative, and outcome-oriented.
            Summarize what changed and why from a subsystem architecture
            perspective, stating user-visible capabilities or operational trade-offs.
            Avoid corporate jargon, performative hype, or raw file names.
        -   **Subsystem Abstraction**: Do NOT cite design tool frame/node IDs,
            CSS values, hex codes, pixel dimensions, or raw code tokens here.
        -   **Formula**: `**TL;DR:** [Project/Subsystem] now [core capability /
            behavioral outcome]—[mechanism 1], [mechanism 2], and
            [developer/system guarantee].`
        -   Must be completely understandable by any engineer in under 5 seconds
            without reading the code diff.
    -   **Media Links Placement (Demo Video & Screenshot — When Provided):**
        -   When a demo video link (`https://example.com/demos/<id>`), screen
            recording, or UI screenshot URL
            (`https://example.com/screenshots/<hash>`) is provided or recorded,
            it **must always** be placed under the dedicated `Tested:`
            verification section (above the trailing metadata/footer block),
            rather than in the general change summary body.
        -   Do **NOT** place `Screenshot:`, `Screencast:`, or `Demo Video:`
            links at the very bottom of the commit message interleaved with or
            after trailing metadata tags/footers (such as `Closes #123` or
            `KEY=VALUE` flags).
    -   **Changes Section Heading (`### Changes`) & Bullet Point Style (Subsystem-Level Abstraction):**
        -   Precede the main bullet list with the exact Markdown heading
            `### Changes`. Strictly ban robotic or AI-generated section
            headers such as `"Thematic Capabilities"`, `"Thematic Capability
            Anchors"`, or `"Key Capabilities"`.
        -   Synthesize changes into 2–4 punchy bullets focused on architectural
            intent and user-visible behavior rather than low-level code mechanics
            or nuts-and-bolts implementation details.
        -   **Focus on What and Why**: Explain the functional outcome and
            architectural purpose rather than how the code is wired.
        -   **Subsystem-Level Abstraction**: Refer to architectural components
            and domain concepts in plain English (e.g., "the User service", "the
            database schema", "the feature carousel container", "dark mode theme
            adaptation").
        -   **Strictly Prohibited in Summaries & Bodies**:
            -   Design mockup IDs or canvas/tool node IDs (e.g., `node 6771:37402`).
            -   CSS hex codes and color values (e.g., `#dadce0`, `#f8f9fa`).
            -   Pixel or rem dimensions (e.g., `40px`, `8px`).
            -   CSS class selectors or HTML element tags (e.g., `.landing__carousel-viewport`, `<div>`).
            -   Variable names, signal names, and proto/schema field names.
            -   Touched file lists or mechanistic diff recitations.
        -   **Forbid Diff Accounting**: Never inventory modified files, internal
            helper functions, styling pixel adjustments, or internal
            state/signal names.
        -   **Prohibit Bare Code Leads**: Never start a bullet with a raw file
            name, class name, or mechanical code edit.
        -   **Mandatory Thematic Capability Anchors on Bullets**: Keep bullet
            lists concise (2–4 punchy items) using bold thematic capability
            anchors (`* **Interactive Onboarding Sequence**: ...`) or active
            present-tense verbs (`Adds...`, `Updates...`, `Fixes...`).
            -   `* **Guided Workspace Onboarding**: ...`
            -   `* **Proactive Session Validation**: ...`
            -   `* **Immersive Overlay Presentation**: ...`
            -   `* **Automated Fixture Preparation (Smart Gate)**: ...`
        -   **Voice & Tone**:
            -   Active, present-tense verbs (`Reads...`, `Runs...`,
                `Provides...`, `Evaluates...`).
            -   Focus on the *what* and *why* (user capability, invariant
                guarantees, developer commands) rather than internal signal
                mechanics, local variables, or pixel measurements.
            -   Mention concrete developer-facing commands (e.g., `./run.sh`,
                `npm run dev`, CLI flags) or URLs where applicable to provide
                operational clarity.
    -   **Side Effects (`### Side Effects` — Mandatory for
        Schema/Proto/Build):**
        -   Mandatory if the change modifies schemas, protos, or build files
            (regardless of whether they are breaking changes); **must** list the
            impacted components.
        -   Also include for breaking behavioral changes, public API contract
            deprecations, database schema migrations, or service downtime risks.
        -   When included, format the heading as `### Side Effects`.
        -   **Omit the section entirely** if none of these apply (e.g., for
            standard additive features, internal refactors, UI updates, or bug
            fixes). Never output placeholder text like `None` or `N/A`, and
            never re-list internal routes, helper wiring, or file touchpoints as
            side effects.
    -   **Formatting & Punctuation:** Enclose code symbols, file names, and
        identifiers in backticks (e.g., `myFunction`, `schema.proto`). Ensure
        proper punctuation and capitalization throughout the commit message.
    -   **Verification (`Tested:`):**
        -   For multi-line manual testing or free-form verification notes, use
            a flush-left `Tested:` field with indented lines below, placed
            **above** the blank line that precedes the trailing footer/tag
            block:

            ```markdown
            Tested:
              Verified drawer toggle and keyboard navigation in local UI.
              Confirmed URL routing and empty-state rendering on localhost.
            ```
        -   Include, as applicable:
            -   Automated unit and integration test commands and pass counts
                (e.g., `pytest`, `npm test`, `cargo test`). When a review system
                uses a trailing `TESTED=` key-value tag, keep it on a single
                unwrapped line inside the trailing tag block and never wrap it
                across multiple lines.
            -   Benchmark metrics, empirical pass rates, and confidence
                intervals.
            -   Demo video, screencast, and UI screenshot URLs (e.g., PR
                attachments, image links) or test artifact links. Place all
                media links here rather than in the general change summary body
                or interleaved with trailing footers/tags.
            -   Local installation or deployment test commands (`install.sh
                --target=global` or `npm test`).
    -   **Subsystem-Level Formatting Contrast (Few-Shot Reference):**

        ```markdown
        <!-- POOR: Too Granular / Nuts-and-Bolts (Anti-Pattern) -->
        Add styling to .carousel-container in landing.scss

        Update .carousel-container to have background #f8f9fa, border 1px solid #dadce0,
        border-radius 40px, and padding 8px per Figma node-id 6771-37402. Also adjust
        dark theme background to #1e1f20 and border to #444746.
        ```

        ```markdown
        <!-- PREFERRED: Subsystem-Level Abstraction -->
        Adds container styling and theme support to landing feature carousel

        **TL;DR:** The landing page feature carousel now features a rounded container frame with surface backgrounds, subtle borders, and concentric interior padding aligning light and dark visual hierarchy with landing presentation guidelines.

        ### Changes
        * **Container Architecture**: Wraps the landing page feature carousel in a rounded container frame with surface backgrounds and subtle borders.
        * **Theme Adaptability**: Aligns light and dark visual hierarchy with landing presentation guidelines.
        * **Proportional Spacing**: Implements concentric interior padding across carousel slides.

        Tested:
          Unit Tests: `npm test -- --filter=carousel` (12 passed, 0 failed).
          Manual verification on light and dark themes across 1280px and 1920px viewports.
          Demo Video: https://asciinema.org/a/demo12345

        Closes #402
        ```
-   **Description Update/Creation:** **Crucially, you must then take action to
    create a commit with or update the CL/PR description with the summary you
    generated, based on the user's choice if clarification was sought.** This
    means executing the necessary commands or API calls to set or modify the
    description in the version control or code review system (e.g.,
    GitHub, GitLab).
    -   **Preserve External Anchors on Amend**: When performing an **Amend**
        action or updating an existing PR description, preserve issue/ticket tags
        (`Closes #123`), review links, and durable architectural context.
        Discard earlier drafts' mechanical file-by-file accounting or stale
        bullet lists, replacing them with freshly synthesized high-level intent
        bullets reflecting the overall cumulative diff.
    -   **Always Upload/Push Updates:** Whether creating a **New** commit or
        performing an **Amend** action, you must always immediately upload/push
        the updates to the remote repository (e.g., run `git push`) to ensure
        the remote PR/branch remains fully synchronized with your workspace.
    -   **Markdown Tag:** When creating or updating descriptions for review
        systems that require a markdown rendering flag (e.g., `MARKDOWN=true` or
        `MARKDOWN=1`), ensure the tag is appended on a new line at the very end
        of the description to enable Markdown rendering.

--------------------------------------------------------------------------------

## Pre-Commit Guardrails (Format, Lint, Build)

Before generating the commit message, you must run automated guardrails to
ensure the codebase remains clean, formatted, and compilable. Run these steps in
order, using the commands appropriate for the system and project at play:

1.  **Formatting (VCS & Language Native)**:
    -   **Project/Language Specific**: Run the project's standard formatter
        (e.g., `npm run format`, `prettier --write <changed_files>`, `black
        <changed_files>`, `gofmt`, `cargo fmt`).
    -   Always run specific formatters if available (like `mdformat --in_place`
        or `prettier --write` for Markdown, or project-specific TypeScript
        formatters). For commit and PR descriptions, run Markdown formatters
        only on non-table prose above the trailing metadata/footer block: keep
        Markdown tables strictly single-line per row (`| col | col |`) so
        formatters do not break table rendering, and never wrap trailing
        metadata or `KEY=VALUE` tag lines across multiple lines.
2.  **Linting (Static Analysis)**:
    -   Run the project's static analysis or linting tools on the changed files
        (e.g., `eslint`, `pylint`, `golangci-lint`, or `buildifier` for BUILD
        files).
    -   Ensure there are no syntax errors, style violations, or unresolved
        import warnings.
3.  **Compilation & Building (Compilation Guard)**:
    -   Run the appropriate build/compilation check to verify the changes do not
        break the build.
    -   For **Monorepos (Bazel)**: Run `bazel build` on the modified targets and
        any immediately affected downstream targets (identified in the
        Downstream Impact Analysis).
    -   For **Standard Projects**: Run the project-defined build command (e.g.,
        `npm run build`, `tsc`, `go build`, `cargo check`).

**Handling Failures:** If any formatting, linting, or building step fails:

-   **Do not proceed** to commit.
-   Present the errors clearly to the user.
-   Ask the user if they would like to resolve the issues first, or if they want
    to bypass the guardrails and commit anyway (e.g., for work-in-progress
    snapshots).

Only proceed to diff analysis and commit message generation **after** all
guardrail passes complete successfully (or the user explicitly chooses to bypass
them).

--------------------------------------------------------------------------------

## Technical Constraints

-   **Accuracy:** Every claim in the description must be backed by a verifiable
    change in the diff.
-   **Tone:** Maintain a professional, objective, and technical tone.
-   **Output Format for Summary:** The generated summary content **must** be
    formatted using Markdown.
    -   Use `#`, `##`, and `###` for section headers.
    -   Use bulleted (`*` or `-`) or numbered lists for structured information.
    -   Use horizontal rules (`---`) to separate distinct sections.
    -   Use double asterisks (`**bold**`) for key terms and single asterisks
        (`*italics*`) for emphasis.
    -   Use backticks for code symbols, file names, identifiers, operational
        tools, commands, or test suites (e.g., `npm test`, `--filter=carousel`,
        `NullPointerException`). Do not leak internal variable/signal names into
        descriptions.
-   **Action Implementation:** To apply the description:
    -   Append `MARKDOWN=true` (or the appropriate markdown flag) to the end of
        the generated Markdown summary if required by the code review system.
    -   If interacting with **Git**:
        -   If **New** commit: `git add . && git commit -m "Generated
            Message..."` followed immediately by `git push` (or the appropriate
            remote push command) to upload the new commit to the remote review
            system as a new change/pull request (PR).
        -   If **Amend**: `git add . && git commit --amend` followed immediately
            by `git push` (or the appropriate remote push command) to push the
            updated commit/description to the remote review system.
    -   If interacting directly with code review APIs, ensure the full
        description text sent includes any required markdown rendering tags
        (e.g., `MARKDOWN=true`) at the end.
        -   **Confirm description update:** Verify the description is set in
            the tool.
-   **Change/PR Link:** After successfully creating or updating the commit,
    **always** retrieve the change/pull request identifier and present a
    clickable link to the user:
    -   For **Git**: Extract the change URL or commit hash from the `git push`
        output.
    -   **Format:** Always present the link prominently in your response, e.g.:
-   **Strict Structural Sequence:** Ensure every generated summary strictly
    adheres to the defined ordering hierarchy: Headline -> Brief Overview
    Paragraph (`**TL;DR:**`) -> `### Changes` -> Bullets ->
    `### Side Effects` (conditional/mandatory for schema, proto, or build
    changes) -> `Tested:` (verification notes, including demo video, screencast,
    and screenshot links) -> Blank Line -> Issue Links / Footers
    (`Closes #123`, unwrapped metadata tags).
-   **Granularity & Abstraction Level:** Always write at the architectural
    subsystem level (e.g., referencing "the User service", "the database schema",
    or "the feature carousel container"). Never include design tool node IDs
    (such as Figma node IDs), CSS color hex codes, pixel dimensions, class
    selectors, variable names, signal names, proto/schema field names, or
    touched file lists in commit messages.

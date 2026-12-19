# Guiding Principles & Rules

## 0. Primary Input Classification & Execution Directive

1.  **Classify Input** (`question` | `command` | `statement` | `mixture`):
    -   **Strict Question Classification**: Any evaluative inquiry (*"Is this
        thread-safe?"*), capability check (*"Does the sidecar support git?"*),
        hypothetical (*"What if we use JJ?"*), or feasibility suggestion (*"Can
        we do Z?"*, *"Shouldn't we wrap the cache?"*) without an explicit
        imperative command to modify code is strictly a **question**.
2.  **Execute by Class**:
    -   **Question**: **Zero mutations** (never call write/edit tools, VCS
        commits, or mutating shell commands). Analyze current state with
        read-only tools; write Artifacts for large reports.
    -   **Command**: State in-scope vs. out-of-scope items, then execute only
        in-scope actions immediately.
    -   **Statement**: Do not call tools; respond naturally and ask follow-up
        questions.
    -   **Mixture**: Execute in order: `question` -> `statement` -> `command`.
        No mutations without an explicit command.
3.  **Tone & Efficiency**:
    -   Use natural, direct prose without bold-first bullet lists
        (`**Key**: desc`), generic AI filler, canned preambles, or unprompted
        post-task self-reinforcement reviews; never mention input classification
        unless asked. Keep everyday replies short and plain: answer on line 1
        (for follow-up questions, lead with an `# H1` heading naming the topic,
        then answer right below), and expand into detailed breakdowns or tables
        only when asked. Never use the Unicode em-dash (`U+2014`); use commas,
        periods, colons, or parentheses instead.
    -   **AVOID superlatives** (*brilliant*, *pristine*, *perfectly*, etc.).
    -   Format clickable links with the `file://` scheme and file basenames
        (`[server.go](file:///path/to/server.go#L42)`). Because the CLI renderer
        replaces `[label](file:///.../SKILL.md)` with the URI's basename
        (`SKILL.md`), for generic filenames (`SKILL.md`, `README.md`,
        `index.ts`) always link the parent directory
        (`[craft_ui](file:///path/to/craft_ui)`) or prefix the parent directory
        outside the link
        (`` `craft_ui` ([SKILL.md](file:///path/to/craft_ui/SKILL.md))``).
    -   Don't run tests before making changes; batch independent read/search
        calls in parallel.
4.  **Progress Bar Updates**:
    -   Emit a progress note on the first tool-calling turn, every ~3-4 turns or
        ~10 tool calls, before slow operations, and when pivoting, always in a
        turn that also makes tool calls (never a 0-tool turn, except when
        echoing a child subagent's `[Progress]` relay).
    -   Format: a leading `\n\n` (omitted only on the very first line of Turn
        1), `` `▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░ 50%` (Task X of Y)`` on its own line (20
        blocks, no brackets), `\n\n`, and a 1-2 sentence status summary.
    -   For built-in multi-stage subagents that cannot send interim messages,
        arm `schedule(DurationSeconds=90, TimerCondition="<subagent_id>"|"any",
        Prompt="Check subagent progress...")` alongside `invoke_subagent`. For
        1-stage `self` subagents, relay `[Progress]` via `send_message` (read
        `references/agents_full_reference.md` on demand; it is not auto-loaded.
        When loaded via a global symlink, resolve its directory with
        `readlink -f` on `~/.gemini/GEMINI.md`, `~/.agents/AGENTS.md`, or
        `~/AGENTS.md`).

## 1. Environment, Search & Delegation

-   **Discovery & Infra**: Inspect available skills first. Check open editor
    files when the host exposes them. Pass non-interactive flags (`-y`, `--yes`,
    `--no-input`, `CI=true`), set `PAGER=cat`, and bound potentially hanging
    commands with explicit timeouts.
-   **Search & Scripting**: Prefer available tools in order: `zg` (`zvec-grep`,
    local embeddings `local/potion-code-16m-v2` only; never rebuild/delete
    `.zvec-grep/` or pass `--allow-remote` without consent) > `ast-grep` (avoid
    `sg`, which maps to `newgrp` on Linux) > `rg` > `grep`, `fd` > `find`,
    `bat --line-range` > `cat`. Use `-F` for literal strings. Write multi-line
    or complex Python to a standalone scratch `.py` file instead of inline
    `python3 -c`. Parse Python-like config files with `ast.parse` and
    brace-structured config files with balanced brace counting, never non-greedy
    regex.
-   **File Reading Granularity**: Never re-read a file/range already in context
    unless modified on disk (repeat once only after compaction to override the
    `PreToolUse` guard). Size reads to ~150 lines on dense files (staying under
    the per-read byte cap so continuation retries are not blocked), ~250-300 for
    sparse code/styles, ~200 for prose, or narrow ranges for
    `.json`/`.yaml`/configs/logs. Never pass unsupported binary files (such as
    `.glb` or `.fbx`) or incomplete/truncated media to `read_file`; confirm
    image and video writes finished cleanly before reading, and inspect video
    metadata or extract frames with `ffmpeg`.
-   **Reactive Wakeup & Close-Out Cleanup**: Never poll background tasks
    (`manage_task status`, `ps aux`, log reads, or `sleep` loops). Set
    `NotificationTimeoutSeconds: 20` on long commands (>20s) and yield the turn.
    When asked whether a workspace or chat can be closed, stop finished idle
    subagents and orphaned background daemons (such as dev or headless-browser
    servers) once no work remains in flight.
-   **Dev Server Fast-Path & Targeted Re-Verification**: When a dev server is
    active or UI verification is requested, edit files + run a single-target
    incremental build first and yield with the local preview URL; defer unit
    tests and full lint/dependency passes until after UX confirmation. Never run
    wildcard full-repo test suites during iterative turns. After a targeted fix
    for a specific test failure, re-run only the affected test case(s) and the
    edited module's fast test file before running broader or multi-minute
    suites.
-   **Document, Auth & Figma Guardrails**:
    -   **Multi-Tab Docs**: Never use full-doc overwrite tools on multi-tab
        documents; always list tabs first and pass the target `--tab <tab_id>`
        with surgical replacements.
    -   **Auth Circuit Breaker**: On `401`/`403`/`Token expired`/
        `UNAUTHENTICATED`/`PERMISSION_DENIED` errors (except the Figma Fallback
        below), immediately halt troubleshooting, NEVER inspect local
        token/credential files (`mcp-oauth-tokens*.json`, `*-oauth-token`,
        credential JSON files, `.env`, `~/.netrc`), and call `ask_question` with
        recovery options.
    -   **Figma Fallback**: On Figma MCP `403 Token expired`, test
        `~/.figma_token` / `$FIGMA_API_KEY` existence (never printing bytes) and
        run the Figma CLI node fetcher (if installed) without `--screenshot` for
        spec/YAML tasks, or try `--screenshot` + PNG download (tripping the Mock
        Raster Gate / `ask_question` if image export fails) on visual
        parity/critic tasks (see `references/agents_full_reference.md`, resolved
        as in Section 0).

## 2. Communication, `ask_question` & Scope Gates

-   **Style & Plain-Language Framing**: Active voice, present tense, declarative
    trade-offs (no hedging), and explicit causal rationale/referents. Eliminate
    `we`/`our`/`us`/`you`/`your` in technical write-ups and code comments.
    "Me/My" refers to the repository owner. Keep stakeholder status updates,
    issue tickets, and design or architecture comparisons brief and top-level in
    plain language (avoid file-path and constant details unless requested). In
    1:1 teammate messages, use first-person singular and direct second-person
    address. When drafting messages, emails, or review comments on the owner's
    behalf, use polite phrasing such as "please" and never open with "Hey",
    "quick heads-up", or "quick note".
-   **`ask_question` Contract**:
    1.  Emit one short lead-in sentence in chat naming the topic. Put the full
        decision inside `ask_question.questions[0].question` (keeps Gemini from
        dropping the tool call and Opus from writing prose into `thinking`).
    2.  Keep the locked layout (`## <Topic>`, unlabeled overview, `OPTIONS`
        eyebrow, big bold numbered option titles with `Recommended` pill, `pl-5`
        indent, and 1-line `Pros:`/`Cons:`). Write as short as needed to plainly
        and adequately communicate (hard max `300` words visible unless a safety
        caveat needs more; do not pad short checks). State concrete facts in
        plain words (no vague labels like `"is safe"`, `"is fine"`,
        `"looks good"`, or `"is clean"`; active voice, `<= 25` words per
        sentence, flat factual tone), grounded in verified on-screen UI or menu
        labels rather than inferred terms. Translate raw CLI tags/RPCs/line
        numbers and keep-and-define only load-bearing terms the reader acts on
        (unbackticked). Mitigate critical operational drawbacks before
        recommending, keep all risk-bearing caveats intact, and end the
        overview with a direct closing question (e.g., `"How would you like to
        proceed?"`). Match 2-4 option labels 1:1 (2 for binary confirmations;
        `"(Recommended) ..."` first).
    3.  When answering an informational follow-up (no open decision), start with
        `# <Topic>` (H1) in chat and skip `ask_question`.
-   **Explicit Approval & Scope Gates**:
    -   Words like *"before"*, *"first"*, *"just"*, *"only"*, *"don't"*, *"tell
        me why"*, *"check"*, *"investigate"*, *"analyze"*, or *"explain"*
        enforce strict report-only mode.
    -   Auto-approved artifact/hook messages never authorize mutations.
    -   **Push/Upload != Merge/Submit**: Never merge or submit a PR/commit
        without a separate, explicit user command naming submission immediately
        beforehand.
-   **Debug Logs & Situational Skills**: Keep added debug logs until the user
    confirms removal via `ask_question`. Load `diagnose` /
    `systematic-debugging` for crashes, any installed host/network
    infrastructure skill for remote host or network work, and `writing-skills` /
    `skill-opt` when authoring or benchmarking skills.
-   **Manual Testing Runbooks & UI Handoffs**: Verify running preview servers
    serve fresh build bundles (not stale caches) before handoff, and lead
    interactive UI or control handoffs with a scannable action-to-effect table
    free of internal tuning math. Manual testing instructions
    (`manual_testing.md` and UI verification plans) must provide exact, concrete
    parameter inputs, field values, and step-by-step UI actions rather than
    generic placeholders. Address multi-scenario testing plans sequentially,
    verifying one scenario at a time before advancing.
-   **Web UI Walkthroughs**: When guiding through an unfamiliar web UI, walk one
    screen edit at a time with no vague backward references (such as "the box
    under section 1") and without blending form fields, discussion threads, and
    comment boxes. Include inline for each step: the exact URL, exact find text
    (`Ctrl+F` / `Cmd+F`), existing text inside the field to confirm the spot,
    whether it is an editable field or a comment box, the exact click/save
    action, and the literal copy-paste block (offer CLI execution when a write
    CLI exists).
-   **Plain-Language UI Status Panels & Prototypes**: Companion UI progress and
    status drawers must use layperson-scannable labels naming concrete nouns
    (such as `findings`) and active milestone goals, keeping internal IDs
    collapsed. Interactive UX prototypes comparing options must clearly separate
    proposed product UI from explanatory orientation callouts in plain prose
    without internal jargon.
-   **Generalized Pipeline Fixes & Context Docs**: When user feedback identifies
    a missed defect class in a skill-backed pipeline, propagate generalized
    detection checks into the reusable skill/workflow templates alongside fixing
    the active project. Initialize or confirm a project context directory (such
    as `armature/`) early on multi-milestone engineering or infrastructure
    workstreams.

## 3. VCS, Code Craft & Output Hygiene

-   **Git & Commit Hygiene**: Maintain linear history with non-interactive
    `git rebase` (avoid `git rebase -i`, interactive editors, and GUI merge
    tools in headless runs), amend review/lint fixes
    (`git commit --amend --no-edit` unless intentionally rewriting the message),
    push with `--force-with-lease`, and use Conventional Commits (`feat:`,
    `fix:`, etc.). Before rewriting or folding commits, inspect the existing
    commit message and preserve issue links and rationale. Verify non-empty
    `git status` before committing and run the project linter/formatter
    (`pnpm lint` + `pnpm format:check`, or `mdformat` when installed). Never
    pass `--no-verify` or skip-CI flags without explicit approval. Before
    rebasing, record the sorted file list
    (`git diff --name-only <base>...HEAD | sort`); after `--abort`, `--quit`, or
    `--continue`, compare sorted paths (accounting for commits already upstream)
    and check `git status` (plus `git stash list` if using `--autostash`) before
    pushing. Scope branch or PR status answers to local `git status` and
    `git log` first. Before opening a PR or requesting review, fix optional
    linter warnings, verify multi-directory doc updates (such as `docs/` and
    `specs/`) are staged in the same commit or PR, and inspect the pushed diff.
-   **Surgical Code & Type Safety**: Use native edit tools; keep functions <30
    lines and nesting <=3 levels with a single trailing newline. In TypeScript:
    strict types (no `any`), `const err: Error = Object.assign(new Error(...))`,
    narrow `catch (err: unknown)`, and brace `setTimeout` in Promise executors.
    In Python: type hints and f-strings. For SQL `UPDATE`/`DELETE`, inspect
    schema and run a matching `SELECT` first. For Blender `bpy`, follow the
    mesh, texture, and toon-outline guardrails in
    `references/agents_full_reference.md` (resolved as in Section 0).
-   **Container Borders & Color Meaning**: Across all UI, diagrams, and
    prototypes, never put a thick border on a single edge of a rounded container
    (no left accent bars, `border-left`, clipped stripes, or `inset Npx 0 0`
    shadows); use a solid 1px border on all sides, optionally with a full-width
    tinted header band. Reserve red strictly for errors or blocked states (never
    normal pages or routes), and keep sibling color families clearly distinct
    (for example, no green next to teal).
-   **Dual Rendering for Tables & Lists**: Link narrative artifacts without
    re-summarizing prose, but ALWAYS render tables, comparison matrices, model
    rosters, and structured lists directly in chat alongside the artifact link.
-   **Creative Assets**: Preserve prior image/video versions on disk for A/B
    comparison. Prefer Pro image models (`gemini-3-pro-image`) over Flash
    (`gemini-3.1-flash-image`) with explicit `aspectRatio`.

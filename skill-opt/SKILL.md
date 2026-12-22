---
name: skill-opt
description: Interactively optimize any agent skill or rule file using automated test generation, trajectory reflection, and validation gating across LLM providers. Use when asked to optimize a skill, refine prompt instructions, benchmark agent rules, or run /skill-opt.
persona: Skill Optimizer
---

# /skill-opt — Interactive Skill & Rule Optimizer

**Purpose:** Interactively optimize any agent skill (`SKILL.md`) or rule file
(`*.md`) using automated test generation, trajectory reflection, and validation
gating powered by Google's Gemini models (or Anthropic, OpenAI, and OpenRouter).

--------------------------------------------------------------------------------

## Architectural Principles

1.  **Decoupled Optimization Roles (Locked Ranked-List Selection):**
    -   **Quota-Aware Locking:** At the start of each run, `sidecar/runner.py` probes each ranked model list top-down once, picks the best available model per role with `judge != target` (no self-judging), and locks them for the entire before/after comparison (no mid-eval fallback).
    -   **Target Model (Gemini default):** `gemini-flash-latest`, `gemini-3.8-flash`, `gemini-3.5-flash-lite` (candidate skill passed via native `system_instruction`).
    -   **Judge Model (Gemini default):** `gemini-pro-latest`, `gemini-3.8-flash`, `gemini-flash-latest` (strict JSON mode, always distinct from the locked target model).
    -   **Optimizer Model (Gemini default):** `gemini-pro-latest`, `gemini-flash-latest`, `gemini-3.8-flash` (returns structured JSON anchor patches). For `--provider anthropic` or `--provider openai`, pass explicit `--target_models`, `--judge_models`, and `--optimizer_models`.
2.  **Optimizer Feedback Boundary (Anti-Reward-Hacking):** The judge separates raw scoring evidence (`audit_rationale`, kept only in the report artifact) from sanitized `optimizer_feedback` (plain-language descriptions of the user-visible behavior gap, stripped of literal test regexes or keywords). Reflection consumes only `optimizer_feedback` so the optimizer never games tests by copying literal check strings into `SKILL.md`.
3.  **Strict Validation Gating & Non-Bypassable Guards:** Candidate edits use fence-aware anchor patches (`replace`, `insert_after`, `delete`) that protect YAML frontmatter and wrap only changed prose lines. They must keep at least 50% of headings, stay within a $\le 35\%$ whitespace-normalized token diff (`autojunk=False`), obey non-bypassable token/byte bounds ($0.65 \le R_{\text{tokens}} \le 1.20$, $R_{\text{bytes}} \le 1.25$), and achieve a strict held-out validation gain (`cand_val > best_val`) with zero per-task regressions and `train`-only reflection.
4.  **Automated Transcript Harvesting (Antigravity):** Scans recent Antigravity compact transcripts (`~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`, or `--brain_dir`) for explicit `read_file` skill loads, tool errors, and explicit user corrections without double-counting `transcript_full.jsonl`.
5.  **`/zoom-out` Plain-Language Communication:** All chat outputs (pre-flight test plans, milestone progress bars, and final summaries) lead with a plain-English Bottom Line Up Front (BLUF), a compact ASCII mental model flow ($\le 5$ nodes), and a 3-Pillar breakdown (*The Problem*, *The Fix*, *The Result & Trade-Off*). Detailed diff ratios, rejected epoch notes, and raw scenario IDs live in the background report artifact rather than cluttering chat.

--------------------------------------------------------------------------------

## Protocol

### Step 1: Intent Routing, Target Ingestion & House Rules

1.  **Natural-Language Intent & Sub-Mode Routing:**
    Infer the requested action and any inline house rules (`--preferences`) from the user's prompt:
    -   **`run` (Full Optimization — Default):** Requests to optimize, improve, or refine a skill/rule file execute the full multi-epoch loop (Steps 1–6).
    -   **`dry-run` (Baseline Audit / Preview):** Requests to preview, audit, or *"show what could be improved"* (as well as ambiguous optimization requests) execute Steps 1–3, run only the baseline evaluation pass, and present a `/zoom-out` diagnostic scorecard **without** running mutation epochs or modifying live files.
    -   **`harvest` (Session Friction Inspection):** Requests to inspect mistakes or *"see what failed in recent sessions"* scan session transcripts (Step 2.1) and output a plain-English `/zoom-out` friction digest without launching rollouts.
    -   **Inline House Rules (`--preferences`):** Preserve any explicit constraints stated by the user (e.g., *"keep under 200 lines"*, *"avoid first-person plural we/our"*) and inject them into both the `[INVARIANT]` rubric tier and the optimizer reflection prompt. Do not invent paths, skill names, or configuration values that the user did not provide.
2.  **Identify & Resolve Target Path(s):**
    -   If no target skill, rule file, or directory was specified, ask: *"Which skill or rule file(s) would you like to optimize? Please provide the file path(s), directory, or skill name."*
    -   **Directory Discovery:** If given a directory path (e.g., `.agents/skills/` or `.agents/rules/`), scan for descendant `SKILL.md` and `*.md` rule files, list them in chat, and prompt via `ask_question` (`"(Recommended) Run batch optimization across all N discovered skills/rules"`, `"Let me select specific files"`, `"Cancel"`).
    -   Resolve all confirmed target paths to strict absolute paths and read each file completely (plus any interdependent producer/consumer skills to verify handoff schemas).

--------------------------------------------------------------------------------

### Step 2: Automated Transcript Mining & Test Matrix Synthesis

1.  **Universal Multi-Platform Transcript Discovery:**
    -   Automatically scan existing session log directories (merging and deduplicating across all detected platforms without interrupting the user unless no logs exist and custom input is needed):
        -   **Antigravity**: `<appDataDir>/brain/` or `~/.gemini/antigravity/brain/`
        -   **Claude Code**: `~/.claude/projects/`, `~/.claude/transcripts/`, `~/.claude/sessions/`
        -   **Cursor / VS Code Copilot**: `~/.cursor/`, `~/.config/Code/User/globalStorage/`, `.vscode/`
        -   **Local Workspace**: `./.sessions/`, `./logs/`, `~/.skillopt/logs/`
    -   Normalize extracted friction turns into a unified schema (`timestamp`, `platform`, `target_skill`, `trigger_prompt`, `failing_turn`, `user_correction`, `error_signal`) and group into orthogonal failure categories.
    -   If no log directories exist (or zero turns reference the target skill), automatically fall back to synthesizing test scenarios from the skill's behavioral contract.
2.  **Synthesize Train & Val Datasets (Cardinality & Adversarial Floor):**
    -   **Minimum Sample Size Floors:** Generate at least **6 training tasks** (`|D_train| >= 6`) and **4 held-out validation tasks** (`|D_val| >= 4`) across disjoint technical domains and at least 2 orthogonal failure categories.
    -   **Adversarial Negative Probe Floor:** At least **40% of all scenarios** must be adversarial negative probes testing boundary violations, malformed inputs, or forbidden tool calls.
    -   **Two-Tier Assertion Rubrics:** Partition each scenario's 4–6 discrete `eval_criteria` into:
        -   `[INVARIANT]`: Hard veto power ($S_{\text{task}} = 0.0$ if any invariant fails). Verifies strict retention of negative prohibitions, consult-first gates, and read-only guardrails.
        -   `[QUALITY]`: Scalar partial credit ($0.0$ to $1.0$) for formatting, completeness, and tone:
            $$S_{\text{task}} = \mathbb{I}(\text{all INVARIANTS pass}) \times \left( \frac{1}{N_{\text{qual}}} \sum_{j=1}^{N_{\text{qual}}} Q_j \right)$$

--------------------------------------------------------------------------------

### Step 3: Unified Pre-Flight Gate & `/gemini-api` Runner Generation

1.  **Silent Environment & Key Resolution:**
    -   Auto-detect `GEMINI_API_KEY` from `os.environ` or shell profiles (`~/.bashrc`, `~/.profile`, `~/.zshrc`)—or `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `OPENROUTER_API_KEY` if the user requested a non-Gemini provider.
    -   Only prompt for an API key if no valid key is discoverable in the environment.
    -   Default the scratch workspace to `.scratch/skillopt_<slug>_<timestamp>/` (or enter cumulative **Session Resumption Mode** setting `seed_skill.md` = `best_skill.md` if an existing session directory was specified).
2.  **Present Unified `/zoom-out` Pre-Flight Plan & Single Launch Modal:**
    Instead of asking multiple serial setup modals, output a single scannable pre-flight overview in chat before calling `ask_question` once:
    -   **Bottom Line Up Front (Plain English):** 1–2 sentences summarizing what skill is being tested, what recurring friction or blind spots were found, and the active model setup (`gemini-flash-latest` target / `gemini-pro-latest` critic).
    -   **Mental Model Flow:**
        ```text
        [Mined Friction + Contract Rules] ──► [10 Test Scenarios] ──► [Validated Skill Update]
        ```
    -   **Plain-Language Test Matrix Table:** Render a clean Markdown table in chat with columns `Split | Scenario | What the User Asks | Expected Agent Behavior (Plain English) | Source` (avoiding raw regexes or mathematical notation in chat).
    -   **Single Launch Gate (`ask_question`):**
        -   *Question:* "How should we run this optimization plan?"
        -   *Options:*
            -   `"(Recommended) Launch full optimization with this test matrix"`
            -   `"Run baseline dry-run only (score current skill without editing)"`
            -   `"Customize test scenarios, assertions, or model provider"`
3.  **Run the Shared Clean-Room Helper (`sidecar/runner.py` + `sidecar/core.py`):**
    Invoke the bundled standard-library runner instead of generating a throwaway `run_optimizer.py` script:
    -   **REST Transport & Model Locking:**
        -   Gemini uses `https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent` with the `x-goog-api-key` request header (never `?key=` in the URL). OpenAI-compatible endpoints honor `OPENAI_BASE_URL`.
        -   **Top-Level `system_instruction`:** Pass the candidate `SKILL.md` text via the provider's native system field (`system_instruction` for Gemini, `system` for Anthropic, `role: "system"` for OpenAI).
        -   **Strict JSON Judging:** Use `responseMimeType: "application/json"` (plus `responseSchema` on Gemini) and parse with `JSONDecoder.raw_decode` (dict-only, strict boolean `passed`, finite `0..1` `score`, and required non-empty `optimizer_feedback` on failures with no fallback to `audit_rationale`).
        -   **Quota-Aware Ranked-List Locking (No Mid-Eval Fallback):** Probe ranked `--target_models`, `--judge_models`, and `--optimizer_models` lists top-down once at run start, pick the best available model per role with `judge != target` (no self-judging), and lock them for the entire before/after comparison. Retry transient errors only on the same pinned model and fail closed on empty replies or exhausted quota.
        -   **Concurrent Batch Rollouts:** Execute task rollouts and judge calls in parallel using `concurrent.futures.ThreadPoolExecutor(max_workers=5)`.
    -   **Built-In Safety & Gating Modules (`sidecar/core.py`):**
        -   **Mixed Deterministic Hash-Split:** Stratifies corrections and tool errors across `train` and `val`; fails closed on empty splits or duplicate task IDs.
        -   **Saturation Statuses:** Exits early as `CONVERGED` (both 100%), `VAL_SATURATED` (`val` 100%), or `TRAIN_SATURATED` (`train` 100%).
        -   **Train-Only Reflection & Step Sizing:** Sends only failing `train` `optimizer_feedback` to the optimizer and sizes edits from the current `train` pass rate (never `val`).
        -   **Anchor Patching & Non-Bypassable Guards:** Applies unique `replace` / `insert_after` / `delete` ops to the Markdown body only (protecting YAML frontmatter and wrapping only changed lines). Rejects `diff_ratio > 0.35` (`autojunk=False`), `token_ratio > 1.20` or `< 0.65`, `byte_ratio > 1.25`, or `< 50%` header retention.
        -   **Strict Monotonic Gate & Safe Delivery:** Accepts a candidate only when `cand_val > best_val`, `cand_train >= best_train`, and zero tasks regress. Commits Git updates inside an isolated `git worktree` after checking live SHA-256 so the active working tree stays untouched.

--------------------------------------------------------------------------------

### Step 4: Background Execution & Reactive Wakeup

1.  Launch `python3 sidecar/runner.py --mode <run|dry-run|harvest>` in the background using `run_command` with `WaitMsBeforeAsync: 10000` and `NotificationTimeoutSeconds: 120`.
2.  **Do not poll:** Wait for the completion notification instead of arming a recurring `schedule` timer or polling `manage_task status`. Emit a concise progress bar update when launching and when reporting results:

    ```markdown
    `▓▓▓▓▓▓▓▓▓▓▓▓░░░░░░░░ 60%` (Task 2 of 3: Epoch 1 Validation — 10/16 scenarios)

    Baseline passed 7 of 10 scenarios but missed the pre-release test verification and clean working-tree checks. Testing a 5-line update on held-out validation scenarios next.
    ```

    -   **Plain-English Exception-Driven Telemetry:** Collapse passing noise into the progress bar. State in 1–2 plain sentences what was just learned or fixed and what happens next, without dumping internal task IDs (`VAL_06`, `TRAIN_34`), regexes, or timer boilerplate.

--------------------------------------------------------------------------------

### Step 5: `/zoom-out` Final Report & Deployment Gate

1.  **Write Formal Proof-of-Verification (POV) Artifact (`skillopt_report_<slug>.md`):**
    Store all detailed technical evidence in the artifact file: sample sizes (`|D_train|`, `|D_val|`), locked model IDs, per-task pass/fail outcomes, token growth ($R_{\text{tokens}}$) and semantic diff ratios, rejected epoch diagnostics, and the full unified diff.
2.  **Render `/zoom-out` Summary in Chat (<350 Words, Scannable in <15s):**
    Keep the in-chat summary high-level, plain-language, and free of statistical clutter:
    -   **Bottom Line Up Front (Plain English):** 1–2 sentences stating what changed in the skill and the overall validation pass-rate improvement (e.g., *"Updated `git-release` so the agent always runs tests before creating a tag and verifies a clean working tree. Held-out pass rate improved from **33% to 100%** (+67% over baseline) with zero regressions."*).
    -   **Mental Model Flow (Compact ASCII, $\le 5$ nodes, $\le 4$ lines):**
        ```text
        [Failure Mode Observed] ──► [Skill Instruction Updated] ──► [New Agent Behavior]
        ```
    -   **The 3-Pillar Breakdown:**
        -   **The Problem:** What mistake or blind spot the agent exhibited on baseline tasks.
        -   **The Fix:** What specific rule or clarification was added to `SKILL.md` in plain conversational language.
        -   **The Result & Trade-Off:** What improves in day-to-day usage, confirming all existing guardrails held (`0 safety/invariant regressions`) and showing net line change (e.g., `+8 lines, -2 lines`).
    -   **Before vs. After Scorecard Table:** Render a clean Markdown table in chat with plain-English capability rows:
        `Capability | Before | After | Status`
    -   **What You Can Safely Ignore Right Now:** A 1-line link to `skillopt_report_<slug>.md` for per-task results, rejected epoch notes, and the raw unified diff.
3.  **Deployment Gate (`ask_question`):**
    -   If running in `dry-run` mode, stop after presenting the baseline `/zoom-out` scorecard and ask if the user wants to launch optimization epochs.
    -   Otherwise, prompt via `ask_question`:
        -   *Question:* "Would you like to deploy the optimized skill to its original path?"
        -   *Options:*
            -   `"(Recommended) Approve and update original file in-place"`
            -   `"Keep optimized file in scratch directory only"`
            -   `"Run another optimization epoch with adjusted criteria"`

--------------------------------------------------------------------------------

### Step 6: Delivery & Rollback

1.  In `--mode run`, `sidecar/runner.py` commits accepted updates onto a new local branch (`skillopt/<skill>-<YYYYMMDD-HHMMSS>`) inside an isolated `git worktree` (leaving the active working tree untouched). If the skill is outside Git or has uncommitted/untracked changes, it writes the candidate to `~/.skillopt/staging/<skill>/SKILL.md` instead.
2.  **Review & Apply:** Inspect `git diff main..skillopt/<skill>-<stamp>` and merge or open a PR when satisfied (or copy from `~/.skillopt/staging/<skill>/SKILL.md` after saving a backup).
3.  **One-Step Rollback:** Delete the unmerged `skillopt/<skill>-<stamp>` branch (`git branch -D ...`) or discard the staged file under `~/.skillopt/staging/<skill>/`.

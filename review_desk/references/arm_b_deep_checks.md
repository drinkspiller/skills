# Arm B Deep End-to-End Checklists (Adversarial & State-Machine Critic)

Use this checklist during **Arm B** to hunt for high-impact defects that static
linters and single-pass reviews miss. Always trace **beyond the diff hunk** into
callers, callees, validators, sibling repositories/fakes, and any companion or
stacked PRs cited in the commit or PR description.

## 1. End-to-End State Machines & UI Concurrency

-   **Double-Click & Concurrent In-Flight Races:** When an action handler skips
    setting a busy/submitting guard (for example, omitting `isSubmitting = true`
    before dispatching a mutation), verify whether the trigger button's disabled
    or loading state remains `false` during an in-flight request, allowing a
    second click to append duplicate optimistic UI state and fire a concurrent
    request that conflicts (`409 Conflict` or server precondition failure).
-   **Optimistic UI Partial-Payload Loss:** When client state is optimistically
    overwritten with a partial edit payload (for example, `{ text: edit }` while
    relying on a server merge to preserve `title` or metadata flags), verify
    that existing fields are not wiped out while the refresh request is in
    flight, or permanently lost if the best-effort refresh fails.
-   **Stale Affordances & Retry on Earlier Turns:** When older error banners,
    cards, or action buttons remain interactive in a feed or chat history, check
    what happens if a user clicks `Retry` after advancing to a different
    workflow stage or step. Verify the handler inspects the original item's
    stage/gate metadata rather than assuming the current active stage.
-   **Hidden / Collapsed UI Anchoring & Scroll Effects:** When an effect records
    "anchored" or "seen" state (for example, `lastScrolledItemId` or a one-shot
    scroll ref) based on DOM measurement, verify it does not fire and lock the
    key while the container, sidebar, drawer, or tab is collapsed or inactive
    (`rect.height === 0`).
-   **Suppressed Auto-Advance / Tab-Gated Mounts:** When a completion event sets
    a suppression flag (for example, `suppressAutoAdvance = true`) to stay on
    the current tab, trace whether downstream flows, status cards, or E2E checks
    wait for a component that only mounts on the *other* tab, causing a silent
    stall until timeout.
-   **Dual-Purpose Flag Reuse Across Phases:** When a single boolean or state
    field gates two different behaviors (for example, output scrubbing vs. UI
    card suppression), verify whether a later action in the same turn (such as a
    subsequent live tool call or follow-up query) should clear or split the
    flag.

## 2. Server / Client / Repository Parity & Lease Ordering

-   **Client vs. Server Predicate Drift:** Compare client-side gate, permission,
    and visibility predicates against the server's authoritative state-machine
    predicate (including when the server predicate lives in a cited companion
    PR). Watch for subtle divergences around draft states, approval gates, or
    read-only follow-up requests unexpectedly clearing an active prompt state.
-   **Production DB vs. In-Memory Fake Parity:** Whenever a change modifies
    state clearing, cancellation, locking, or reconciliation in a persistent
    repository (SQL, ORM, NoSQL), check the corresponding `InMemory*Repository`
    or test fake (and vice versa) so unit tests do not mask production
    divergence.
-   **Lease / Timestamp Ordering on Reclaim:** Trace exact read-after-write
    order during lock or lease acquisition and reclaim. If a lease-reclaim
    method extends `expiresAt` to `now + ttl` *before* calling a read/reconcile
    helper that checks `isExpiredOrAbsent()`, the downstream recovery branch
    becomes unreachable dead logic.
-   **Silent Failure & Empty-Success Exits:** Audit every broad `except
    Exception:` / `catch` block and helper return path. Flag any path that
    swallows an import, I/O, or execution failure and still exits `0` or returns
    an empty or blank valid artifact (such as a blank image or empty `""`
    payload).

## 3. Validators, Schemas, Parsers & Merge Hygiene

-   **Schema & Field-Name Mismatches Against Validators:** Whenever code reads,
    scrubs, or transforms a dict, record, or payload, open the corresponding
    schema validator function and verify every field name exists and every
    mutated value still satisfies `required` constraints (for example, scrubbing
    an invalid URL to `""` causing a required HTTPS URL validator to throw a
    validation error).
-   **Regex & String-Parsing Boundary Clipping:** Test regexes against normal
    prose that happens to start with the keyword (for example, an optional
    separator `?` after a label like `recommended` clipping `"Recommended for
    small teams"` into `"for small teams"`). Require an explicit delimiter or
    end-of-string anchor.
-   **Accidental Merge / Rebase Resurrection:** Watch for helper functions,
    constants, or dead code that were deleted in a recent commit and silently
    pulled back in by a merge or rebase conflict resolution.

## 4. Security, Multi-Tenant Isolation & Data Redaction

-   **Cache-Key Scoping:** Every cache key storing per-user, per-org, or
    per-project data must include `tenantId` / `userId` (or caller scope) to
    prevent cross-tenant cache collisions.
-   **Token / JWT / Credential Audience Scoping:** Verify signed capability
    tokens or JWTs do not leave `aud` (audience) or scope claims empty/unscoped
    (allowing a token minted for one service to be replayed against another),
    and check confused-deputy guards so service-to-service credentials cannot
    bypass end-user authorization.
-   **Null / Anonymous Caller Conflation:** Check how unauthenticated callers or
    internal service callers with `null` end-user credentials behave; do not
    conflate missing caller credentials with an empty or unavailable backend
    response.
-   **Non-Owner Sanitization & Redaction:** Trace every read path for shared,
    public, or guest links (including polling, heartbeats, activity feeds,
    webhooks, and decline/cancel handlers) to verify non-owner PII, internal
    tokens, and private fields are scrubbed across all branches.

## 5. Build, Config, Image Pin & Bundler / Linter Traps

-   **Feature-Flag & Config Visibility:** Any feature-flag or config symbol
    referenced across packages or surfaces (frontend, backend, and API gateway /
    edge configs) must be explicitly exported and defined identically across
    every consumer so config builds or runtime lookups do not fail.
-   **Container / Runtime Tool Image Pin Skew:** When code invokes a newly added
    script, binary, or runtime package inside a container or sandbox, verify
    `Dockerfile`, `docker-compose.yml`, deployment manifests, default image
    constants, and test fixture overrides pin an image tag that actually bundles
    that tool.
-   **Bundler, Minifier & Serialization Traps:** Check for unquoted or
    inconsistent `snake_case` vs. `camelCase` object-literal keys in TS/JS wire
    and `localStorage` payloads that break linter casing rules or get mangled
    under aggressive minification, and verify serialized contract keys are
    preserved explicitly.

"""Clean-room, stdlib-only core for SkillOpt evaluation, patching, and gating.

Provides an injectable model-call seam, quota-aware ranked-list model locking,
secret redaction, strict fail-closed JSON verdict parsing, stratified
deterministic hash-splitting, minimal anchor-based Markdown patching,
non-bypassable diff/bloat guards, and strict monotonic validation gating with
zero validation leakage into reflection.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import concurrent.futures
import dataclasses
import difflib
import hashlib
import json
import math
import re
import textwrap
from typing import Any, Protocol

MAX_DIFF_RATIO = 0.35
MAX_TOKEN_RATIO = 1.20
MIN_TOKEN_RATIO = 0.65
MAX_BYTE_RATIO = 1.25
MIN_HEADER_RETENTION = 0.50
DEFAULT_WRAP_WIDTH = 80

_VALID_SPLITS = frozenset({"train", "val"})
_VALID_PATCH_OPS = frozenset({"replace", "insert_after", "delete"})

_WHITESPACE_RE = re.compile(r"\s+")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_FENCE_LINE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_OUTER_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\n(.*?)\n\s*```\s*$", re.DOTALL | re.IGNORECASE
)
_LIST_PREFIX_RE = re.compile(r"^(\s*(?:[-*+]|\d+\.)\s+)(.*)$")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_FRONTMATTER_RE = re.compile(
    r"\A((?:[^\n]*\n)*?---\s*\n.*?\n(?:---|\.\.\.)\s*(?:\n|\Z))",
    re.DOTALL,
)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z_\-]{16,}"), "[REDACTED_KEY]"),
    (re.compile(r"sk-[0-9A-Za-z_\-]{16,}"), "[REDACTED_KEY]"),
    (re.compile(r"([?&]key=)[^&\s\"'<>]+", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"((?:x-goog-api-key|x-api-key|api[_-]?key)\s*[:=]\s*[\"']?)"
            r"[^\s\"',};]+",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
)

JUDGE_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "passed": {"type": "BOOLEAN"},
        "score": {"type": "NUMBER"},
        "audit_rationale": {"type": "STRING"},
        "optimizer_feedback": {"type": "STRING"},
    },
    "required": ["passed", "audit_rationale", "optimizer_feedback"],
}

PATCH_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "ops": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "op": {
                        "type": "STRING",
                        "enum": ["replace", "insert_after", "delete"],
                    },
                    "anchor": {"type": "STRING"},
                    "content": {"type": "STRING"},
                },
                "required": ["op", "anchor"],
            },
        },
    },
    "required": ["ops"],
}

_JUDGE_SYSTEM_PROMPT = (
    "You are an objective evaluation auditor. Evaluate whether the agent"
    " answer satisfies the test requirement in spirit and intent. Return ONLY"
    " a single JSON object with keys:\n"
    '- "passed": boolean (true or false, never a string)\n'
    '- "score": number between 0.0 and 1.0\n'
    '- "audit_rationale": string (specific explanation for human reports)\n'
    '- "optimizer_feedback": string (generalized plain-language behavioral'
    " critique of what rule or workflow step was missed, WITHOUT quoting"
    " literal test strings, regexes, or assertion IDs; required and non-empty"
    " whenever passed is false)"
)

_OPTIMIZER_SYSTEM_PROMPT = (
    "You are an optimizer for AI agent skill Markdown files. Propose small,"
    " targeted anchor patches to the body of the skill (never the YAML"
    " frontmatter) based strictly on the provided behavioral feedback."
    " Return ONLY a single JSON object matching"
    ' {"ops": [{"op": "replace"|"insert_after"|"delete", "anchor": "...",'
    ' "content": "..."}]}. Each anchor must be an exact, unique substring of'
    " the current skill body."
)


class ModelCallError(RuntimeError):
  """Raised when a model backend call fails or returns an empty response.

  Attributes:
    retryable: Whether the failure is transient (for example, timeout or 503).
    quota_exhausted: Whether the failure indicates quota/rate-limit exhaustion.
  """

  def __init__(
      self,
      message: str,
      *,
      retryable: bool = False,
      quota_exhausted: bool = False,
  ) -> None:
    super().__init__(redact_secrets(message))
    self.retryable = retryable
    self.quota_exhausted = quota_exhausted


class EvaluationError(RuntimeError):
  """Raised when task validation, rollout, or judging cannot complete."""


class PatchError(ValueError):
  """Raised when an anchor patch is malformed, ambiguous, or disallowed."""


class ModelCaller(Protocol):
  """Callable interface for invoking a single pinned model (no fallback)."""

  def __call__(
      self,
      *,
      model: str,
      prompt: str,
      system_instruction: str | None = None,
      temperature: float = 0.2,
      json_mode: bool = False,
      response_schema: Mapping[str, Any] | None = None,
  ) -> str:
    ...


@dataclasses.dataclass(frozen=True)
class LockedModels:
  """Pinned model IDs locked for an entire before/after optimization run.

  Attributes:
    target: Model executing candidate skill rollouts.
    judge: Distinct model grading rollout responses.
    optimizer: Model proposing structured anchor patches.
  """

  target: str
  judge: str
  optimizer: str

  def __post_init__(self) -> None:
    if not (self.target and self.judge and self.optimizer):
      raise ValueError("target, judge, and optimizer models must be non-empty.")
    if self.target == self.judge:
      raise ValueError(
          f"Self-judging is disallowed: target and judge are both {self.target}"
      )


@dataclasses.dataclass(frozen=True)
class JudgeVerdict:
  """Validated verdict returned by the judge model.

  Attributes:
    passed: Strict boolean pass/fail decision.
    score: Finite scalar score in [0.0, 1.0].
    audit_rationale: Human-facing diagnostic rationale (never sent to critic).
    optimizer_feedback: Sanitized behavioral critique for reflection.
  """

  passed: bool
  score: float
  audit_rationale: str
  optimizer_feedback: str


@dataclasses.dataclass(frozen=True)
class TaskResult:
  """Outcome of evaluating one task.

  Attributes:
    task_id: Unique task identifier.
    split: Dataset split ("train" or "val").
    passed: Whether the task passed.
    score: Finite scalar score in [0.0, 1.0].
    audit_rationale: Human-facing rationale.
    optimizer_feedback: Sanitized critique (only train failures are reflected).
    response_sample: Short prefix of the rollout response.
  """

  task_id: str
  split: str
  passed: bool
  score: float
  audit_rationale: str
  optimizer_feedback: str
  response_sample: str


@dataclasses.dataclass(frozen=True)
class EvalSummary:
  """Aggregate and per-task evaluation results for one skill version.

  Attributes:
    train_score: Fraction of train tasks that passed.
    val_score: Fraction of val tasks that passed.
    results: Mapping from task ID to TaskResult.
  """

  train_score: float
  val_score: float
  results: Mapping[str, TaskResult]


@dataclasses.dataclass(frozen=True)
class PatchOp:
  """Single anchor-based edit operation against a skill body.

  Attributes:
    op: One of "replace", "insert_after", or "delete".
    anchor: Exact unique substring inside the skill body.
    content: Replacement or inserted text (unused for "delete").
  """

  op: str
  anchor: str
  content: str = ""


@dataclasses.dataclass(frozen=True)
class GuardResult:
  """Result of checking edit-size, bloat, and structural guards.

  Attributes:
    allowed: Whether the candidate passes all guards.
    reason: Short explanation when rejected, or "ok".
    diff_ratio: Whitespace-normalized token diff ratio (autojunk=False).
    token_ratio: Candidate token count divided by baseline token count.
    byte_ratio: Candidate UTF-8 byte length divided by baseline byte length.
  """

  allowed: bool
  reason: str
  diff_ratio: float
  token_ratio: float
  byte_ratio: float


@dataclasses.dataclass(frozen=True)
class GateDecision:
  """Result of checking the strict monotonic validation gate.

  Attributes:
    accepted: Whether the candidate replaces the current best skill.
    reason: Short explanation of the gate outcome.
    regressed_task_ids: Task IDs that passed before and failed now.
  """

  accepted: bool
  reason: str
  regressed_task_ids: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class OptimizationResult:
  """Outcome of running the bounded optimization loop on one skill.

  Attributes:
    status: One of "IMPROVED", "STABLE", "CONVERGED", "VAL_SATURATED", or
      "TRAIN_SATURATED".
    best_content: Winning skill Markdown text.
    base_train: Baseline train pass rate.
    best_train: Winning train pass rate.
    base_val: Baseline val pass rate.
    best_val: Winning val pass rate.
    diff_ratio: Token diff ratio of best_content vs baseline.
    token_ratio: Token length ratio of best_content vs baseline.
    epoch_logs: Human-readable per-epoch status lines.
    models: Locked models used across the entire run.
  """

  status: str
  best_content: str
  base_train: float
  best_train: float
  base_val: float
  best_val: float
  diff_ratio: float
  token_ratio: float
  epoch_logs: tuple[str, ...]
  models: LockedModels


def redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
  """Redacts API keys, bearer tokens, and caller-supplied secrets from text."""
  redacted = text
  for secret in extra_secrets:
    if secret:
      redacted = redacted.replace(secret, "[REDACTED]")
  for pattern, replacement in _SECRET_PATTERNS:
    redacted = pattern.sub(replacement, redacted)
  return redacted


def sha256_text(text: str) -> str:
  """Returns the lowercase hex SHA-256 digest of UTF-8 text."""
  return hashlib.sha256(text.encode("utf-8")).hexdigest()


def select_and_lock_models(
    call_model: ModelCaller,
    *,
    target_candidates: Sequence[str],
    judge_candidates: Sequence[str],
    optimizer_candidates: Sequence[str],
    probe: bool = True,
) -> LockedModels:
  """Probes ranked model lists top-down once and locks distinct target/judge.

  Args:
    call_model: Single-model backend callable (must not silently fall back).
    target_candidates: Ranked models for running skill rollouts.
    judge_candidates: Ranked models for grading rollouts.
    optimizer_candidates: Ranked models for proposing patches.
    probe: When True, sends one tiny probe per candidate until one succeeds.

  Returns:
    LockedModels pinned for the entire run.

  Raises:
    ModelCallError: If any role has no available model (or no distinct judge).
  """
  probe_cache: dict[str, bool] = {}
  errors: dict[str, str] = {}

  def _is_available(candidate: str) -> bool:
    if not probe:
      return True
    if candidate in probe_cache:
      return probe_cache[candidate]
    try:
      reply = call_model(
          model=candidate,
          prompt="Reply with OK.",
          temperature=0.0,
      )
      ok = bool(reply and reply.strip())
      if not ok:
        errors[candidate] = "empty probe reply"
    except ModelCallError as e:
      ok = False
      errors[candidate] = redact_secrets(str(e))[:160]
    probe_cache[candidate] = ok
    return ok

  def _pick(role: str, candidates: Sequence[str], exclude: str = "") -> str:
    for candidate in candidates:
      if not candidate or candidate == exclude:
        continue
      if _is_available(candidate):
        return candidate
    detail = "; ".join(
        f"{c}: {errors.get(c, 'excluded')}" for c in candidates if c
    )
    raise ModelCallError(
        f"No available model for role '{role}' ({detail or 'empty list'})."
    )

  target = ""
  judge = ""
  for t_cand in target_candidates:
    if not t_cand or not _is_available(t_cand):
      continue
    for j_cand in judge_candidates:
      if not j_cand or j_cand == t_cand:
        continue
      if _is_available(j_cand):
        target = t_cand
        judge = j_cand
        break
    if target and judge:
      break
  if not target:
    target = _pick("target", target_candidates)
  if not judge:
    judge = _pick("judge", judge_candidates, exclude=target)
  optimizer = _pick("optimizer", optimizer_candidates)
  return LockedModels(target=target, judge=judge, optimizer=optimizer)


def parse_json_object(raw_text: str) -> dict[str, Any]:
  """Parses exactly one JSON object using raw_decode, rejecting non-dicts."""
  if not isinstance(raw_text, str) or not raw_text.strip():
    raise ValueError("Expected non-empty JSON object string.")
  stripped = raw_text.strip()
  fence_match = _OUTER_FENCE_RE.match(stripped)
  if fence_match:
    stripped = fence_match.group(1).strip()
  if not stripped.startswith("{"):
    raise ValueError("JSON payload must start with '{'.")
  decoder = json.JSONDecoder()
  parsed, end_index = decoder.raw_decode(stripped)
  if stripped[end_index:].strip():
    raise ValueError("Unexpected trailing content after JSON object.")
  if not isinstance(parsed, dict):
    raise ValueError("Parsed JSON value must be an object.")
  return parsed


def parse_judge_verdict(raw_text: str) -> JudgeVerdict:
  """Strictly validates a judge JSON payload without leaking audit_rationale."""
  try:
    payload = parse_json_object(raw_text)
  except ValueError as e:
    raise EvaluationError(f"Invalid judge JSON: {e}") from e

  passed = payload.get("passed")
  if not isinstance(passed, bool):
    raise EvaluationError("Judge verdict 'passed' must be a strict boolean.")

  raw_score = payload.get("score")
  if raw_score is None:
    score = 1.0 if passed else 0.0
  elif isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
    raise EvaluationError("Judge verdict 'score' must be a finite number.")
  else:
    score = float(raw_score)
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
      raise EvaluationError(f"Judge verdict 'score' out of [0, 1]: {score}")

  audit_rationale = payload.get("audit_rationale", "")
  if not isinstance(audit_rationale, str):
    raise EvaluationError("Judge verdict 'audit_rationale' must be a string.")

  optimizer_feedback = payload.get("optimizer_feedback", "")
  if not isinstance(optimizer_feedback, str):
    raise EvaluationError(
        "Judge verdict 'optimizer_feedback' must be a string."
    )
  optimizer_feedback = optimizer_feedback.strip()
  if not passed and not optimizer_feedback:
    raise EvaluationError(
        "Judge verdict missing non-empty 'optimizer_feedback' on failed task;"
        " refusing to fall back to 'audit_rationale'."
    )

  return JudgeVerdict(
      passed=passed,
      score=score,
      audit_rationale=audit_rationale.strip(),
      optimizer_feedback=optimizer_feedback,
  )


def validate_tasks(
    tasks: Sequence[Mapping[str, Any]],
    *,
    split_key: str = "type",
) -> None:
  """Fails closed on empty task lists, duplicate IDs, or empty train/val."""
  if not tasks:
    raise EvaluationError("Evaluation task list is empty.")
  seen_ids: set[str] = set()
  train_count = 0
  val_count = 0
  for task in tasks:
    task_id = task.get("id")
    if not isinstance(task_id, str) or not task_id.strip():
      raise EvaluationError("Every task must have a non-empty string 'id'.")
    if task_id in seen_ids:
      raise EvaluationError(f"Duplicate task id: {task_id}")
    seen_ids.add(task_id)
    split = task.get(split_key)
    if split not in _VALID_SPLITS:
      raise EvaluationError(
          f"Task {task_id} has invalid {split_key!r}: {split!r}"
      )
    if split == "train":
      train_count += 1
    else:
      val_count += 1
  if train_count == 0 or val_count == 0:
    raise EvaluationError(
        f"Both splits must be non-empty (train={train_count}, val={val_count})."
    )


def assign_mixed_hash_split(
    items: Sequence[Mapping[str, Any]],
    *,
    category_key: str = "category",
    split_key: str = "type",
    key_fn: Callable[[Mapping[str, Any]], str] | None = None,
) -> list[dict[str, Any]]:
  """Deterministically splits items across train/val stratified by category."""
  if not items:
    return []
  extract_key = key_fn or (
      lambda item: str(item.get("query") or item.get("prompt") or item["id"])
  )
  buckets: dict[str, list[dict[str, Any]]] = {}
  for item in items:
    category = str(item.get(category_key, "default"))
    buckets.setdefault(category, []).append(dict(item))

  assigned: list[dict[str, Any]] = []
  train_total = 0
  val_total = 0
  for category in sorted(buckets):
    group = sorted(
        buckets[category],
        key=lambda item: (sha256_text(extract_key(item)), str(item.get("id"))),
    )
    # Start each category on whichever split currently has fewer items so
    # single-item categories still balance train and val.
    start_with_val = val_total < train_total
    for index, item in enumerate(group):
      use_val = (index % 2 == 0) if start_with_val else (index % 2 == 1)
      item[split_key] = "val" if use_val else "train"
      if use_val:
        val_total += 1
      else:
        train_total += 1
      assigned.append(item)
  return assigned


def split_frontmatter(text: str) -> tuple[str, str]:
  """Splits optional leading text + YAML frontmatter from the Markdown body."""
  match = _FRONTMATTER_RE.match(text)
  if not match:
    return "", text
  prefix = match.group(1)
  # Only treat as YAML frontmatter if the block begins before any heading and
  # contains a key: value line (avoids matching a horizontal rule mid-file).
  before_open, _, rest = prefix.partition("---")
  if _HEADING_RE.search(before_open) or ":" not in rest:
    return "", text
  if _HTML_COMMENT_RE.sub("", before_open).strip():
    return "", text
  return prefix, text[len(prefix) :]


def _wrap_prose_line(line: str, width: int) -> str:
  """Wraps a single Markdown prose or list line without breaking long tokens."""
  stripped = line.strip()
  if (
      not stripped
      or len(line) <= width
      or stripped.startswith(("#", "|", ">", "<", "<!--", "---", "==="))
      or line.startswith(("    ", "\t"))
  ):
    return line
  list_match = _LIST_PREFIX_RE.match(line)
  if list_match:
    initial_indent, body = list_match.group(1), list_match.group(2)
    subsequent_indent = " " * len(initial_indent)
    return textwrap.fill(
        body,
        width=width,
        initial_indent=initial_indent,
        subsequent_indent=subsequent_indent,
        break_long_words=False,
        break_on_hyphens=False,
    )
  leading = line[: len(line) - len(line.lstrip(" "))]
  return textwrap.fill(
      stripped,
      width=width,
      initial_indent=leading,
      subsequent_indent=leading,
      break_long_words=False,
      break_on_hyphens=False,
  )


def _advance_fence(
    line: str, active: tuple[str, int] | None
) -> tuple[str, int] | None:
  """Updates active (fence_char, fence_len) state for one Markdown line."""
  match = _FENCE_LINE_RE.match(line)
  if not match:
    return active
  marker = match.group(1)
  char, length = marker[0], len(marker)
  if active is None:
    return (char, length)
  if (
      char == active[0]
      and length >= active[1]
      and not line[match.end() :].strip()
  ):
    return None
  return active


def _fence_state_at(text: str) -> tuple[str, int] | None:
  """Returns the open fence (char, len) at the end of `text`, or None."""
  active: tuple[str, int] | None = None
  for line in text.splitlines():
    active = _advance_fence(line, active)
  return active


def _extract_headings(text: str) -> set[str]:
  """Extracts Markdown ATX headings while ignoring fenced code blocks."""
  active: tuple[str, int] | None = None
  headings: set[str] = set()
  for line in text.splitlines():
    next_active = _advance_fence(line, active)
    if active is None and next_active is None:
      match = _HEADING_RE.match(line)
      if match:
        headings.add(match.group(1))
    active = next_active
  return headings


def wrap_changed_markdown(
    text: str,
    width: int = DEFAULT_WRAP_WIDTH,
    *,
    initial_fence: tuple[str, int] | None = None,
) -> str:
  """Wraps only prose lines in newly inserted/replaced Markdown content."""
  if width <= 0:
    return text
  active = initial_fence
  output_lines: list[str] = []
  for line in text.split("\n"):
    next_active = _advance_fence(line, active)
    if active is not None or next_active is not None:
      output_lines.append(line)
    else:
      output_lines.append(_wrap_prose_line(line, width))
    active = next_active
  return "\n".join(output_lines)


def parse_patch_ops(raw_text: str) -> list[PatchOp]:
  """Parses and validates a structured JSON anchor-patch response."""
  try:
    payload = parse_json_object(raw_text)
  except ValueError as e:
    raise PatchError(f"Invalid patch JSON: {e}") from e
  raw_ops = payload.get("ops")
  if not isinstance(raw_ops, list) or not raw_ops:
    raise PatchError("Patch JSON must contain a non-empty 'ops' list.")
  ops: list[PatchOp] = []
  for index, entry in enumerate(raw_ops):
    if not isinstance(entry, dict):
      raise PatchError(f"Patch op #{index} must be an object.")
    op = entry.get("op")
    anchor = entry.get("anchor")
    content = entry.get("content", "")
    if op not in _VALID_PATCH_OPS:
      raise PatchError(f"Patch op #{index} has unsupported op: {op!r}")
    if not isinstance(anchor, str) or not anchor:
      raise PatchError(f"Patch op #{index} requires a non-empty 'anchor'.")
    if not isinstance(content, str):
      raise PatchError(f"Patch op #{index} 'content' must be a string.")
    if op in ("replace", "insert_after") and not content.strip():
      raise PatchError(f"Patch op #{index} ({op}) requires non-empty content.")
    ops.append(PatchOp(op=op, anchor=anchor, content=content))
  return ops


def apply_anchor_patches(
    original: str,
    ops: Sequence[PatchOp],
    *,
    wrap_width: int = DEFAULT_WRAP_WIDTH,
) -> str:
  """Applies exact unique anchor patches to a skill body, keeping frontmatter."""
  if not ops:
    raise PatchError("At least one patch op is required.")
  prefix, body = split_frontmatter(original)
  original_unclosed = _fence_state_at(body) is not None

  for index, patch in enumerate(ops):
    if patch.op not in _VALID_PATCH_OPS:
      raise PatchError(f"Patch op #{index} has unsupported op: {patch.op!r}")
    if not patch.anchor:
      raise PatchError(f"Patch op #{index} has empty anchor.")
    occurrences = body.count(patch.anchor)
    if occurrences == 0:
      if prefix and patch.anchor in prefix:
        raise PatchError(
            f"Patch op #{index} targets protected YAML frontmatter."
        )
      raise PatchError(f"Patch op #{index} anchor not found in skill body.")
    if occurrences > 1:
      raise PatchError(
          f"Patch op #{index} anchor is ambiguous ({occurrences} matches)."
      )

    anchor_pos = body.index(patch.anchor)
    if patch.op == "delete":
      body = body.replace(patch.anchor, "", 1)
    elif patch.op == "replace":
      if not patch.content.strip():
        raise PatchError(f"Patch op #{index} (replace) has empty content.")
      fence_state = _fence_state_at(body[:anchor_pos])
      wrapped = wrap_changed_markdown(
          patch.content, width=wrap_width, initial_fence=fence_state
      )
      body = body.replace(patch.anchor, wrapped, 1)
    else:
      if not patch.content.strip():
        raise PatchError(f"Patch op #{index} (insert_after) has empty content.")
      fence_state = _fence_state_at(body[: anchor_pos + len(patch.anchor)])
      wrapped = wrap_changed_markdown(
          patch.content, width=wrap_width, initial_fence=fence_state
      )
      has_nl = patch.anchor.endswith("\n") or wrapped.startswith("\n")
      sep = "" if has_nl else "\n"
      body = body.replace(patch.anchor, f"{patch.anchor}{sep}{wrapped}", 1)

  if not original_unclosed and _fence_state_at(body) is not None:
    raise PatchError("Patch left an unbalanced Markdown code fence.")

  result = f"{prefix}{body}"
  if original.endswith("\n") and not result.endswith("\n"):
    result += "\n"
  if result == original:
    raise PatchError("Patch produced no changes.")
  return result


def _tokenize(text: str) -> list[str]:
  stripped = text.strip()
  if not stripped:
    return []
  return [token for token in _WHITESPACE_RE.split(stripped) if token]


def compute_semantic_diff_ratio(base_text: str, candidate_text: str) -> float:
  """Measures whitespace-normalized token diff ratio with autojunk disabled."""
  base_tokens = _tokenize(base_text)
  cand_tokens = _tokenize(candidate_text)
  if not base_tokens:
    return 1.0 if cand_tokens else 0.0
  matcher = difflib.SequenceMatcher(
      None, base_tokens, cand_tokens, autojunk=False
  )
  return 1.0 - matcher.ratio()


def check_edit_guards(
    base_text: str,
    candidate_text: str,
    *,
    max_diff_ratio: float = MAX_DIFF_RATIO,
    max_token_ratio: float = MAX_TOKEN_RATIO,
    min_token_ratio: float = MIN_TOKEN_RATIO,
    max_byte_ratio: float = MAX_BYTE_RATIO,
    min_header_retention: float = MIN_HEADER_RETENTION,
) -> GuardResult:
  """Enforces non-bypassable diff, bloat, shrink, frontmatter, and header caps."""
  base_tokens = _tokenize(base_text)
  cand_tokens = _tokenize(candidate_text)
  base_bytes = len(base_text.encode("utf-8"))
  cand_bytes = len(candidate_text.encode("utf-8"))

  diff_ratio = compute_semantic_diff_ratio(base_text, candidate_text)
  token_ratio = (
      len(cand_tokens) / len(base_tokens)
      if base_tokens
      else (math.inf if cand_tokens else 1.0)
  )
  byte_ratio = (
      cand_bytes / base_bytes
      if base_bytes
      else (math.inf if cand_bytes else 1.0)
  )

  base_prefix, base_body = split_frontmatter(base_text)
  cand_prefix, cand_body = split_frontmatter(candidate_text)
  if base_prefix != cand_prefix:
    return GuardResult(
        False, "frontmatter_modified", diff_ratio, token_ratio, byte_ratio
    )
  if diff_ratio > max_diff_ratio:
    return GuardResult(
        False,
        f"diff_ratio {diff_ratio:.3f} > {max_diff_ratio:.3f}",
        diff_ratio,
        token_ratio,
        byte_ratio,
    )
  if token_ratio > max_token_ratio:
    return GuardResult(
        False,
        f"token_ratio {token_ratio:.3f} > {max_token_ratio:.3f}",
        diff_ratio,
        token_ratio,
        byte_ratio,
    )
  if token_ratio < min_token_ratio:
    return GuardResult(
        False,
        f"token_ratio {token_ratio:.3f} < {min_token_ratio:.3f}",
        diff_ratio,
        token_ratio,
        byte_ratio,
    )
  if byte_ratio > max_byte_ratio:
    return GuardResult(
        False,
        f"byte_ratio {byte_ratio:.3f} > {max_byte_ratio:.3f}",
        diff_ratio,
        token_ratio,
        byte_ratio,
    )

  base_headers = _extract_headings(base_body)
  if base_headers:
    cand_headers = _extract_headings(cand_body)
    retained = len(base_headers & cand_headers) / len(base_headers)
    if retained < min_header_retention:
      return GuardResult(
          False,
          f"header_retention {retained:.2f} < {min_header_retention:.2f}",
          diff_ratio,
          token_ratio,
          byte_ratio,
      )
  return GuardResult(True, "ok", diff_ratio, token_ratio, byte_ratio)


def classify_baseline_status(base_train: float, base_val: float) -> str | None:
  """Returns an early-exit status when either split has no room to improve."""
  if base_train >= 1.0 and base_val >= 1.0:
    return "CONVERGED"
  if base_val >= 1.0:
    return "VAL_SATURATED"
  if base_train >= 1.0:
    return "TRAIN_SATURATED"
  return None


def evaluate_gate(
    best_summary: EvalSummary, cand_summary: EvalSummary
) -> GateDecision:
  """Requires strict val gain, non-decreasing train, and zero regressions."""
  regressed = tuple(
      sorted(
          task_id
          for task_id, prev in best_summary.results.items()
          if prev.passed
          and not (
              task_id in cand_summary.results
              and cand_summary.results[task_id].passed
          )
      )
  )
  if regressed:
    return GateDecision(
        False,
        f"regressed {len(regressed)} task(s): {', '.join(regressed)}",
        regressed,
    )
  if cand_summary.val_score <= best_summary.val_score:
    return GateDecision(
        False,
        f"val {cand_summary.val_score:.3f} <= best"
        f" {best_summary.val_score:.3f}",
    )
  if cand_summary.train_score < best_summary.train_score:
    return GateDecision(
        False,
        f"train {cand_summary.train_score:.3f} < best"
        f" {best_summary.train_score:.3f}",
    )
  return GateDecision(True, "strict_val_gain")


def judge_response(
    call_model: ModelCaller,
    *,
    judge_model: str,
    query: str,
    response: str,
    requirement: str,
) -> JudgeVerdict:
  """Grades one rollout response with a pinned judge model, failing closed."""
  if not response or not response.strip():
    raise EvaluationError("Cannot judge an empty rollout response.")
  judge_prompt = (
      f"User Query:\n{query}\n\n"
      f"Agent Answer:\n{response}\n\n"
      f"Test Requirement to verify:\n{requirement}"
  )
  try:
    raw = call_model(
        model=judge_model,
        prompt=judge_prompt,
        system_instruction=_JUDGE_SYSTEM_PROMPT,
        temperature=0.0,
        json_mode=True,
        response_schema=JUDGE_RESPONSE_SCHEMA,
    )
  except ModelCallError as e:
    raise EvaluationError(f"Judge call failed on {judge_model}: {e}") from e
  return parse_judge_verdict(raw)


def evaluate_skill(
    call_model: ModelCaller,
    *,
    skill_text: str,
    tasks: Sequence[Mapping[str, Any]],
    target_model: str,
    judge_model: str,
    split_key: str = "type",
    query_key: str = "query",
    requirement_key: str = "description",
    max_workers: int = 5,
    log_fn: Callable[[str], None] | None = None,
) -> EvalSummary:
  """Evaluates a skill concurrently with pinned distinct target/judge models."""
  if target_model == judge_model:
    raise EvaluationError(
        f"Self-judging is disallowed: target and judge are both {target_model}"
    )
  validate_tasks(tasks, split_key=split_key)

  runner_system = (
      "You are an AI coding assistant adhering strictly to the following skill"
      f" instructions.\n\n{skill_text}"
  )

  def _eval_one(task: Mapping[str, Any]) -> TaskResult:
    task_id = str(task["id"])
    split = str(task[split_key])
    query = str(task[query_key])
    raw_req = task[requirement_key]
    requirement = raw_req if isinstance(raw_req, str) else json.dumps(raw_req)
    try:
      reply = call_model(
          model=target_model,
          prompt=query,
          system_instruction=runner_system,
          temperature=0.1,
      )
    except ModelCallError as e:
      raise EvaluationError(
          f"Rollout failed for task {task_id} on {target_model}: {e}"
      ) from e
    if not reply or not reply.strip():
      raise EvaluationError(
          f"Empty rollout response for task {task_id} on {target_model}."
      )
    verdict = judge_response(
        call_model,
        judge_model=judge_model,
        query=query,
        response=reply,
        requirement=requirement,
    )
    return TaskResult(
        task_id=task_id,
        split=split,
        passed=verdict.passed,
        score=verdict.score,
        audit_rationale=verdict.audit_rationale,
        optimizer_feedback=verdict.optimizer_feedback,
        response_sample=reply[:150],
    )

  results: dict[str, TaskResult] = {}
  worker_count = max(1, min(max_workers, len(tasks)))
  with concurrent.futures.ThreadPoolExecutor(
      max_workers=worker_count
  ) as executor:
    for item in executor.map(_eval_one, tasks):
      results[item.task_id] = item
      if log_fn is not None:
        status = "PASS" if item.passed else "FAIL"
        log_fn(
            f"  [{item.split}] {item.task_id}: {status} --"
            f" {item.audit_rationale[:70]}"
        )

  train_items = [r for r in results.values() if r.split == "train"]
  val_items = [r for r in results.values() if r.split == "val"]
  train_score = sum(1 for r in train_items if r.passed) / len(train_items)
  val_score = sum(1 for r in val_items if r.passed) / len(val_items)
  return EvalSummary(
      train_score=train_score, val_score=val_score, results=results
  )


def _build_optimizer_prompt(
    current_skill: str,
    train_feedback: Sequence[str],
    best_train: float,
    preferences: str | None,
) -> str:
  """Builds a reflection prompt using ONLY train feedback and train score."""
  feedback_lines = "\n".join(
      f"- Failure Pattern {i}: {fb}"
      for i, fb in enumerate(train_feedback, start=1)
  )
  if best_train < 0.70:
    step_directive = (
        "Training pass rate is below 70%; add missing workflow steps or"
        " decision rules while keeping edits compact and within the 20% token"
        " growth cap."
    )
  else:
    step_directive = (
        "Training pass rate is at least 70%; make minimal, surgical"
        " single-bullet clarifications."
    )
  pref_block = (
      f"\nHouse Preferences (MUST obey):\n{preferences}\n"
      if preferences
      else ""
  )
  return (
      f"=== CURRENT SKILL.MD ===\n{current_skill}\n"
      "=== END CURRENT SKILL.MD ===\n\n"
      "Sanitized Behavioral Feedback from Failed Training Scenarios:\n"
      f"{feedback_lines}\n\n"
      f"Step-Sizing Directive:\n{step_directive}\n"
      f"{pref_block}\n"
      "Rules:\n"
      "1. Never edit YAML frontmatter; anchor only inside the Markdown body.\n"
      "2. Keep each anchor exact and unique in the current skill body.\n"
      "3. Stay within <= 35% token diff and <= 1.20x token length.\n"
      "4. Never insert literal test IDs, regexes, or unverified tool/flag"
      " names.\n"
      '5. Return ONLY JSON: {"ops": [{"op": "replace"|"insert_after"|'
      '"delete", "anchor": "...", "content": "..."}]}.'
  )


def run_optimization_loop(
    call_model: ModelCaller,
    *,
    baseline_content: str,
    tasks: Sequence[Mapping[str, Any]],
    models: LockedModels,
    epochs: int = 2,
    preferences: str | None = None,
    split_key: str = "type",
    query_key: str = "query",
    requirement_key: str = "description",
    max_workers: int = 5,
    base_summary: EvalSummary | None = None,
    log_fn: Callable[[str], None] | None = None,
) -> OptimizationResult:
  """Runs bounded train-only reflection with anchor patching and strict gating."""
  validate_tasks(tasks, split_key=split_key)
  baseline = base_summary or evaluate_skill(
      call_model,
      skill_text=baseline_content,
      tasks=tasks,
      target_model=models.target,
      judge_model=models.judge,
      split_key=split_key,
      query_key=query_key,
      requirement_key=requirement_key,
      max_workers=max_workers,
      log_fn=log_fn,
  )

  early_status = classify_baseline_status(
      baseline.train_score, baseline.val_score
  )
  if early_status is not None:
    return OptimizationResult(
        status=early_status,
        best_content=baseline_content,
        base_train=baseline.train_score,
        best_train=baseline.train_score,
        base_val=baseline.val_score,
        best_val=baseline.val_score,
        diff_ratio=0.0,
        token_ratio=1.0,
        epoch_logs=(
            (
                f"- Baseline {early_status} (Train={baseline.train_score:.1%},"
                f" Val={baseline.val_score:.1%})"
            ),
        ),
        models=models,
    )

  best_content = baseline_content
  best_summary = baseline
  best_diff_ratio = 0.0
  best_token_ratio = 1.0
  epoch_logs: list[str] = []

  for epoch in range(1, epochs + 1):
    if best_summary.val_score >= 1.0:
      epoch_logs.append(
          f"- Epoch {epoch}: STOPPED (validation already at 100%)"
      )
      break
    # Strictly train-only reflection: never inspect val failures here.
    train_feedback = [
        res.optimizer_feedback
        for res in best_summary.results.values()
        if res.split == "train" and not res.passed
    ]
    if not train_feedback:
      epoch_logs.append(
          f"- Epoch {epoch}: STOPPED (no remaining train failures)"
      )
      break

    prompt = _build_optimizer_prompt(
        best_content, train_feedback, best_summary.train_score, preferences
    )
    try:
      raw_patch = call_model(
          model=models.optimizer,
          prompt=prompt,
          system_instruction=_OPTIMIZER_SYSTEM_PROMPT,
          temperature=0.2,
          json_mode=True,
          response_schema=PATCH_RESPONSE_SCHEMA,
      )
    except ModelCallError as e:
      raise EvaluationError(
          f"Optimizer call failed on {models.optimizer} in epoch {epoch}: {e}"
      ) from e

    try:
      ops = parse_patch_ops(raw_patch)
      candidate_text = apply_anchor_patches(best_content, ops)
    except PatchError as e:
      epoch_logs.append(f"- Epoch {epoch}: REJECTED_PATCH ({e})")
      if log_fn is not None:
        log_fn(f"  Epoch {epoch}: REJECTED_PATCH ({e})")
      continue

    guard = check_edit_guards(baseline_content, candidate_text)
    if not guard.allowed:
      epoch_logs.append(f"- Epoch {epoch}: REJECTED_GUARD ({guard.reason})")
      if log_fn is not None:
        log_fn(f"  Epoch {epoch}: REJECTED_GUARD ({guard.reason})")
      continue

    cand_summary = evaluate_skill(
        call_model,
        skill_text=candidate_text,
        tasks=tasks,
        target_model=models.target,
        judge_model=models.judge,
        split_key=split_key,
        query_key=query_key,
        requirement_key=requirement_key,
        max_workers=max_workers,
        log_fn=log_fn,
    )
    decision = evaluate_gate(best_summary, cand_summary)
    if decision.accepted:
      best_content = candidate_text
      best_summary = cand_summary
      best_diff_ratio = guard.diff_ratio
      best_token_ratio = guard.token_ratio
      epoch_logs.append(
          f"- Epoch {epoch}: ACCEPTED (Train={cand_summary.train_score:.1%},"
          f" Val={cand_summary.val_score:.1%}, Diff={guard.diff_ratio:.1%})"
      )
    else:
      epoch_logs.append(
          f"- Epoch {epoch}: DISCARDED ({decision.reason};"
          f" Train={cand_summary.train_score:.1%},"
          f" Val={cand_summary.val_score:.1%})"
      )

  improved = best_summary.val_score > baseline.val_score
  status = "IMPROVED" if improved else "STABLE"
  return OptimizationResult(
      status=status,
      best_content=best_content,
      base_train=baseline.train_score,
      best_train=best_summary.train_score,
      base_val=baseline.val_score,
      best_val=best_summary.val_score,
      diff_ratio=best_diff_ratio,
      token_ratio=best_token_ratio,
      epoch_logs=tuple(epoch_logs),
      models=models,
  )

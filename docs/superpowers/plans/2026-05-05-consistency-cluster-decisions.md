# Consistency Cluster Decisions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Change consistency correction from term-level rejection to cluster-level context with pair-level decisions.

**Architecture:** The deterministic checker still produces pair candidates. A new decision layer groups related pairs into small clusters for AI review, records every pair decision, applies only `fix` decisions, keeps `no_change` as evidence, and sends only `manual` or invalid decisions to GUI review.

**Tech Stack:** Python, unittest, JSON artifacts, existing GUI worker summary.

---

### Task 1: Pair Decision Model

**Files:**
- Modify: `glossary_review.py`
- Test: `tests/test_glossary_review_fix_parser.py`

- [x] Add tests for the real case:
  - `신성 / 신성 포인트` returns `no_change`.
  - `포인트 / 신성 포인트` returns `fix`.
  - The `fix` for `포인트 / 신성 포인트` must be accepted even though `신성 포인트` also appears in a `no_change` pair.

- [x] Add parser support for decision payloads:
  - Input can be an array of pair decision objects.
  - `decision` must be one of `fix`, `no_change`, `manual`.
  - `fixes` can be a dict using Korean term keys.

### Task 2: Cluster Payload

**Files:**
- Modify: `glossary_review.py`
- Test: `tests/test_glossary_review_fix_parser.py`

- [x] Add a function that groups connected pair issues by shared Korean term.
- [x] Build an AI payload with:
  - `group_terms`
  - `entries`
  - `pairs`
- [x] Keep batch size based on clusters, not isolated pair count.

### Task 3: Decision Artifact

**Files:**
- Modify: `glossary_review.py`
- Modify: `glossary_pipeline.py`
- Modify: `gui/worker.py`
- Test: `tests/test_gui_worker_guardrails.py`

- [x] Add `consistency_decisions_output.json` / `_consistency_decisions.json`.
- [x] Save all pair decisions there.
- [x] Continue writing `fixes_output.json` with only automatically applicable fixes.
- [x] Manual review items must include cluster terms and pair decisions.

### Task 4: GUI Review Display

**Files:**
- Modify: `gui/worker.py`
- Modify: `gui/fixes_dialog.py` or existing dialog data mapping
- Test: `tests/test_gui_worker_guardrails.py`

- [x] Keep the current table working for old rejected fix items.
- [x] For new decision items, show:
  - term group
  - pair
  - original translations
  - suggested translations when any
  - reason

### Task 5: Verification

**Files:**
- Modify: `docs/dev_log.md`

- [x] Run targeted tests:
  - `python -B -m unittest tests.test_glossary_review_fix_parser tests.test_gui_worker_guardrails -v`
- [x] Run related consistency tests:
  - `python -B -m unittest tests.test_glossary_core_consistency tests.test_glossary_review_recheck -v`
- [x] Run format check:
  - `git diff --check`
- [x] Record summary and reason in `docs/dev_log.md`.

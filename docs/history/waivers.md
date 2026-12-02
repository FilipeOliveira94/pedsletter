# Phase waivers (frozen)

Copied from `DECISIONS.md` at the epics migration (2026-12-02). Not maintained.

A waiver lets work skip a roadmap rule for a stated scope and time (`ROADMAP.md`: "Do not start a phase before its dependencies are met, or before an explicit waiver is recorded in `DECISIONS.md`").

| ID | Rule waived | What it allows | Decided | Ends |
| --- | --- | --- | --- | --- |
| W1 | Phase gate: phase 2 starts only after phase 1 | Phase 2 issues follow their own issue-level dependencies, so they can start before phase 1 closes. Until F2-05 exists, Filipe dispatches the generation run, uploads the validated file and merges the PR himself after CI passes. The checks are the same | Filipe, 2026-11-26 (D5 in [`docs/history/plan-review-2026-11-26.md`](plan-review-2026-11-26.md)) Ended 2026-11-30: F2-05's first App PR (#37) merged by itself |
| W2 | Phase gate: phase 3 starts only after phase 2 | F3-08 (free-tier model survey) runs before phase 3. It is a check of provider docs with no code and no API call; F3-09 keeps its dependencies | Filipe, 2026-11-28, in the F3-08 thread | Ended 2026-11-28: F3-08 delivered (PR #23) |

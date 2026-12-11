## Summary
- Briefly describe the architectural change or enhancement.

## Quality & Governance Checklist
- [ ] Strict Pydantic v2 contracts (`extra="forbid"`) preserved
- [ ] Mandatory Human-in-the-Loop (`HTTP 409`) export gate preserved
- [ ] `python -m ruff check src tests scripts` passes cleanly
- [ ] `python -m pytest -v` passes with zero regressions
- [ ] `python scripts/run_eval_gate.py --repeat-runs 3` passes all LLM & OWASP thresholds

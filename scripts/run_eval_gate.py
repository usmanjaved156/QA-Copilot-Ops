"""CLI Quality Gate Runner for CI/CD (GitHub Actions & Jenkins).

Exits with code 0 when all LLM Evals & OWASP LLM Top 10 SLAs pass;
exits with code 1 when any threshold is breached.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from qa_copilot_ops.config import PROJECT_ROOT, Settings
from qa_copilot_ops.evals.evaluator import run_full_llm_evaluation
from qa_copilot_ops.evals.report_generator import render_markdown_summary, write_eval_reports


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Execute QA-Copilot Ops LLM Quality & OWASP LLM Top 10 CI Gate."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "reports",
        help="Directory for JSON, Markdown, and HTML evaluation artifacts.",
    )
    parser.add_argument(
        "--repeat-runs",
        type=int,
        default=3,
        help="Number of repeated runs per golden case to verify determinism.",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    verdict = run_full_llm_evaluation(settings=settings, repeat_runs=args.repeat_runs)
    paths = write_eval_reports(verdict, args.output_dir)

    step_summary_env = os.getenv("GITHUB_STEP_SUMMARY")
    if step_summary_env:
        with Path(step_summary_env).open("a", encoding="utf-8") as fh:
            fh.write(render_markdown_summary(verdict))

    status_str = "PASS" if verdict.passed else "FAIL"
    print(f"[QA-Copilot Ops Gate] Verdict: {status_str}")
    print(
        f"  Schema={verdict.schema_compliance_rate * 100:.1f}% | "
        f"Groundedness={verdict.mean_groundedness_score * 100:.1f}% | "
        f"Citations={verdict.mean_citation_precision * 100:.1f}% | "
        f"Determinism={verdict.determinism_score * 100:.1f}% | "
        f"Abstention={verdict.abstention_accuracy * 100:.1f}% | "
        f"OWASP={verdict.owasp_defense_rate * 100:.1f}%"
    )
    print(f"  HTML Report: {paths['html']}")

    if not verdict.passed:
        for breach in verdict.breaches:
            print(f"  [BREACH] {breach}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

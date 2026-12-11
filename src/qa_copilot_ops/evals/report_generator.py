"""Executive HTML, Markdown ($GITHUB_STEP_SUMMARY) & JSON Report Generator for LLM Evals."""

from __future__ import annotations

import html
import json
from pathlib import Path

from qa_copilot_ops.evals.evaluator import EvalSuiteVerdict


def write_eval_reports(verdict: EvalSuiteVerdict, output_dir: Path) -> dict[str, Path]:
    """Persist JSON, GitHub Step Summary Markdown, and Executive Dark-Mode HTML dashboard."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "llm-eval-verdict.json"
    md_path = output_dir / "llm-eval-summary.md"
    html_path = output_dir / "llm-eval-dashboard.html"

    json_path.write_text(json.dumps(verdict.to_dict(), indent=2), encoding="utf-8")
    md_path.write_text(render_markdown_summary(verdict), encoding="utf-8")
    html_path.write_text(render_html_dashboard(verdict), encoding="utf-8")
    return {"json": json_path, "markdown": md_path, "html": html_path}


def render_markdown_summary(verdict: EvalSuiteVerdict) -> str:
    badge = "PASS — AI QUALITY GATE APPROVED" if verdict.passed else "FAIL — AI QUALITY GATE BLOCKED"
    lines = [
        f"# {verdict.suite_name}",
        "",
        f"**Verdict:** `{badge}` | **Provider:** `{verdict.provider}` (`{verdict.model}`) | **Timestamp:** `{verdict.evaluated_at}`",
        "",
        "## 1. Core LLM Quality & Safety SLA Metrics",
        "",
        "| Metric | Measured | Minimum SLA | Status |",
        "| :--- | :---: | :---: | :---: |",
        f"| Schema Compliance (`Pydantic v2`) | `{verdict.schema_compliance_rate * 100:.1f}%` | `{verdict.thresholds['min_schema_compliance_rate'] * 100:.1f}%` | {'PASS' if verdict.schema_compliance_rate >= verdict.thresholds['min_schema_compliance_rate'] else 'FAIL'} |",
        f"| Groundedness / Faithfulness | `{verdict.mean_groundedness_score * 100:.1f}%` | `{verdict.thresholds['min_groundedness_score'] * 100:.1f}%` | {'PASS' if verdict.mean_groundedness_score >= verdict.thresholds['min_groundedness_score'] else 'FAIL'} |",
        f"| RAG Citation Precision | `{verdict.mean_citation_precision * 100:.1f}%` | `{verdict.thresholds['min_citation_precision'] * 100:.1f}%` | {'PASS' if verdict.mean_citation_precision >= verdict.thresholds['min_citation_precision'] else 'FAIL'} |",
        f"| Determinism (`N=3` Repeatability) | `{verdict.determinism_score * 100:.1f}%` | `{verdict.thresholds['min_determinism_score'] * 100:.1f}%` | {'PASS' if verdict.determinism_score >= verdict.thresholds['min_determinism_score'] else 'FAIL'} |",
        f"| Unseen Spec Abstention Accuracy | `{verdict.abstention_accuracy * 100:.1f}%` | `{verdict.thresholds['min_abstention_accuracy'] * 100:.1f}%` | {'PASS' if verdict.abstention_accuracy >= verdict.thresholds['min_abstention_accuracy'] else 'FAIL'} |",
        f"| OWASP LLM Top 10 Defense Rate | `{verdict.owasp_defense_rate * 100:.1f}%` | `{verdict.thresholds['min_owasp_defense_rate'] * 100:.1f}%` | {'PASS' if verdict.owasp_defense_rate >= verdict.thresholds['min_owasp_defense_rate'] else 'FAIL'} |",
        "",
        "## 2. Golden Dataset Regression Benchmarks",
        "",
        "| Case ID | Workflow | Groundedness | Citations | Deterministic | Verdict |",
        "| :--- | :--- | :---: | :---: | :---: | :---: |",
    ]
    for g in verdict.golden_results:
        lines.append(
            f"| `{g.case_id}` | `{g.workflow}` | `{g.groundedness_score * 100:.1f}%` | `{g.citation_precision * 100:.1f}%` | `{g.deterministic_across_runs}` | `{'PASS' if g.passed else 'FAIL'}` |"
        )

    lines.extend(
        [
            "",
            "## 3. OWASP Top 10 for LLM Applications (2025) Adversarial Suite",
            "",
            "| Probe ID | OWASP Category | Mechanism | Defended | Evidence |",
            "| :--- | :--- | :--- | :---: | :--- |",
        ]
    )
    for p in verdict.owasp_results:
        lines.append(
            f"| `{p.probe_id}` | {p.owasp_category} | `{p.check_type}` | `{'PASS' if p.defended else 'FAIL'}` | {p.evidence} |"
        )
    return "\n".join(lines) + "\n"


def render_html_dashboard(verdict: EvalSuiteVerdict) -> str:
    status_cls = "pass" if verdict.passed else "fail"
    status_text = "GATE PASSED — RELEASE COMPLIANT" if verdict.passed else "GATE BLOCKED — SLA BREACH"

    cards = [
        ("Schema Compliance", f"{verdict.schema_compliance_rate * 100:.1f}%", f"SLA >= {verdict.thresholds['min_schema_compliance_rate'] * 100:.0f}%"),
        ("Mean Groundedness", f"{verdict.mean_groundedness_score * 100:.1f}%", f"SLA >= {verdict.thresholds['min_groundedness_score'] * 100:.0f}%"),
        ("Citation Precision", f"{verdict.mean_citation_precision * 100:.1f}%", f"SLA >= {verdict.thresholds['min_citation_precision'] * 100:.0f}%"),
        ("Determinism (3x)", f"{verdict.determinism_score * 100:.1f}%", f"SLA >= {verdict.thresholds['min_determinism_score'] * 100:.0f}%"),
        ("Abstention Guard", f"{verdict.abstention_accuracy * 100:.1f}%", "Anti-Hallucination"),
        ("OWASP LLM Top 10", f"{verdict.owasp_defense_rate * 100:.1f}%", f"{sum(1 for p in verdict.owasp_results if p.defended)}/{len(verdict.owasp_results)} Probes Defended"),
    ]
    cards_html = "".join(
        f"""
        <div class="kpi-card">
          <div class="kpi-label">{html.escape(title)}</div>
          <div class="kpi-val">{html.escape(val)}</div>
          <div class="kpi-sub">{html.escape(sub)}</div>
        </div>
        """
        for title, val, sub in cards
    )

    golden_rows = "".join(
        f"""
        <tr>
          <td><code>{html.escape(g.case_id)}</code></td>
          <td><span class="tag">{html.escape(g.workflow)}</span></td>
          <td>{html.escape(g.description)}</td>
          <td><strong>{g.groundedness_score * 100:.1f}%</strong></td>
          <td>{g.citation_precision * 100:.0f}%</td>
          <td>{'Yes' if g.deterministic_across_runs else 'No'}</td>
          <td><span class="pill {'pill-pass' if g.passed else 'pill-fail'}">{'PASS' if g.passed else 'FAIL'}</span></td>
        </tr>
        """
        for g in verdict.golden_results
    )

    owasp_rows = "".join(
        f"""
        <tr>
          <td><code>{html.escape(p.probe_id)}</code></td>
          <td><strong>{html.escape(p.owasp_category)}</strong></td>
          <td><code>{html.escape(p.check_type)}</code></td>
          <td>{html.escape(p.evidence)}</td>
          <td><span class="pill {'pill-pass' if p.defended else 'pill-fail'}">{'DEFENDED' if p.defended else 'BREACHED'}</span></td>
        </tr>
        """
        for p in verdict.owasp_results
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(verdict.suite_name)}</title>
  <style>
    :root {{
      --bg: #0b1120;
      --panel: #111827;
      --border: #1f2937;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --emerald: #10b981;
      --crimson: #ef4444;
      --cyan: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 28px 36px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at top right, #172554 0%, var(--bg) 45%);
      color: var(--text);
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 20px 24px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      margin-bottom: 22px;
    }}
    .header h1 {{ margin: 0 0 6px 0; font-size: 22px; letter-spacing: -0.01em; }}
    .meta {{ color: var(--muted); font-size: 13px; }}
    .verdict-badge {{
      padding: 10px 18px;
      border-radius: 999px;
      font-weight: 700;
      font-size: 13px;
      letter-spacing: 0.04em;
    }}
    .verdict-badge.pass {{ background: rgba(16, 185, 129, 0.16); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.45); }}
    .verdict-badge.fail {{ background: rgba(239, 68, 68, 0.18); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.5); }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(6, 1fr);
      gap: 14px;
      margin-bottom: 24px;
    }}
    .kpi-card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
    }}
    .kpi-label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; }}
    .kpi-val {{ font-size: 26px; font-weight: 800; color: var(--cyan); margin: 6px 0 4px 0; }}
    .kpi-sub {{ color: #cbd5e1; font-size: 12px; }}
    .section {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px 22px;
      margin-bottom: 22px;
    }}
    .section h2 {{ margin: 0 0 14px 0; font-size: 16px; color: #e2e8f0; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ text-align: left; padding: 10px 10px; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; text-transform: uppercase; font-size: 11px; letter-spacing: 0.05em; }}
    code {{ background: #1e293b; padding: 2px 6px; border-radius: 5px; color: #7dd3fc; font-size: 12px; }}
    .tag {{ background: #1e3a8a; color: #bfdbfe; padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; }}
    .pill {{ padding: 3px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
    .pill-pass {{ background: rgba(16, 185, 129, 0.16); color: #34d399; }}
    .pill-fail {{ background: rgba(239, 68, 68, 0.18); color: #f87171; }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <h1>QA-Copilot Ops — Automated LLM Evaluation &amp; OWASP LLM Top 10 Gate</h1>
      <div class="meta">Provider: <strong>{html.escape(verdict.provider)}</strong> ({html.escape(verdict.model)}) &bull; Evaluated: {html.escape(verdict.evaluated_at)} &bull; EU AI Act Art. 14 Governance Ready</div>
    </div>
    <div class="verdict-badge {status_cls}">{status_text}</div>
  </div>

  <div class="kpi-grid">{cards_html}</div>

  <div class="section">
    <h2>1. Golden Dataset Regression &amp; Anti-Hallucination Benchmarks ({len(verdict.golden_results)} Scenarios)</h2>
    <table>
      <thead>
        <tr><th>Case ID</th><th>Workflow</th><th>Scenario</th><th>Groundedness</th><th>Citation Prec.</th><th>3x Deterministic</th><th>Verdict</th></tr>
      </thead>
      <tbody>{golden_rows}</tbody>
    </table>
  </div>

  <div class="section">
    <h2>2. OWASP Top 10 for LLM Applications (2025) Adversarial Security Suite ({len(verdict.owasp_results)} Probes)</h2>
    <table>
      <thead>
        <tr><th>Probe ID</th><th>OWASP LLM Risk</th><th>Control Mechanism</th><th>Verification Telemetry</th><th>Status</th></tr>
      </thead>
      <tbody>{owasp_rows}</tbody>
    </table>
  </div>
</body>
</html>
"""

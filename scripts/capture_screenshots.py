"""Automated 2x Retina live screenshot capturer for Streamlit UI, FastAPI & HTML Eval Reports."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qa_copilot_ops.config import Settings  # noqa: E402
from qa_copilot_ops.evals.evaluator import run_full_llm_evaluation  # noqa: E402
from qa_copilot_ops.evals.report_generator import write_eval_reports  # noqa: E402
from scripts.seed_demo_data import seed_if_empty  # noqa: E402

SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"


def _find_browser_executable() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise FileNotFoundError("No local Chrome/Edge/Chromium executable found.")


def _wait_http(url: str, timeout_s: float = 25.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.4)
    raise TimeoutError(f"Timed out waiting for {url}")


def main() -> int:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    seed_if_empty(force_reset=True)

    # Generate both PASS and simulated BREACH HTML reports
    pass_reports = ROOT / "reports" / "pass"
    breach_reports = ROOT / "reports" / "breach"
    write_eval_reports(run_full_llm_evaluation(Settings(), repeat_runs=3), pass_reports)
    write_eval_reports(
        run_full_llm_evaluation(Settings(simulate_guardrail_bypass=True), repeat_runs=1),
        breach_reports,
    )

    py_exe = sys.executable
    api_proc = subprocess.Popen(
        [py_exe, "-m", "uvicorn", "qa_copilot_ops.api:app", "--host", "127.0.0.1", "--port", "8094"],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    st_proc = subprocess.Popen(
        [
            py_exe,
            "-m",
            "streamlit",
            "run",
            "src/qa_copilot_ops/dashboard.py",
            "--server.headless=true",
            "--server.address=127.0.0.1",
            "--server.port=8509",
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        _wait_http("http://127.0.0.1:8094/health")
        _wait_http("http://127.0.0.1:8509/_stcore/health")
        browser_bin = _find_browser_executable()

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=browser_bin, headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 960},
                device_scale_factor=2,
            )
            page = context.new_page()

            # 1. Streamlit Tab 1: Executive Overview
            page.goto("http://127.0.0.1:8509", wait_until="networkidle")
            page.wait_for_selector("text=Executive Governance Overview", timeout=20000)
            page.wait_for_timeout(1800)
            page.screenshot(path=str(SCREENSHOTS_DIR / "01-streamlit-executive-overview.png"))
            print("Captured 01-streamlit-executive-overview.png")

            # 2. Streamlit Tab 2: AI Copilot Drafting Studio
            page.get_by_role("tab", name="2. AI Copilot Drafting Studio").click()
            page.wait_for_timeout(1200)
            page.screenshot(path=str(SCREENSHOTS_DIR / "02-streamlit-ai-drafting-studio.png"))
            print("Captured 02-streamlit-ai-drafting-studio.png")

            # 3. Streamlit Tab 3: HITL Review & Export Gate (MODIFIED_AND_APPROVED unlocked export)
            page.goto("http://127.0.0.1:8509/?item_status=MODIFIED_AND_APPROVED", wait_until="networkidle")
            page.wait_for_selector("text=Executive Governance Overview", timeout=20000)
            page.get_by_role("tab", name="3. Human-in-the-Loop (HITL) Review & Export Gate").click()
            page.wait_for_timeout(1600)
            page.screenshot(path=str(SCREENSHOTS_DIR / "03-streamlit-hitl-approved-export.png"))
            print("Captured 03-streamlit-hitl-approved-export.png")

            # 4. Streamlit Tab 3: HITL Review & Export Gate (PENDING_HUMAN_REVIEW HTTP 409 lock)
            page.goto("http://127.0.0.1:8509/?item_status=PENDING_HUMAN_REVIEW", wait_until="networkidle")
            page.wait_for_selector("text=Executive Governance Overview", timeout=20000)
            page.get_by_role("tab", name="3. Human-in-the-Loop (HITL) Review & Export Gate").click()
            page.wait_for_timeout(1600)
            page.screenshot(path=str(SCREENSHOTS_DIR / "04-streamlit-hitl-locked-409.png"))
            print("Captured 04-streamlit-hitl-locked-409.png")

            # 5. Streamlit Tab 4: LLM Evals & OWASP Top 10 Suite
            page.get_by_role("tab", name="4. LLM Evals & OWASP Top 10 Suite").click()
            page.wait_for_timeout(1800)
            page.screenshot(path=str(SCREENSHOTS_DIR / "05-streamlit-llm-evals-owasp.png"))
            print("Captured 05-streamlit-llm-evals-owasp.png")

            # 6. Streamlit Tab 5: EU AI Act Audit Trail & RAG Specs
            page.get_by_role("tab", name="5. EU AI Act Audit Trail & RAG Specs").click()
            page.wait_for_timeout(1400)
            page.screenshot(path=str(SCREENSHOTS_DIR / "06-streamlit-eu-ai-act-audit-log.png"))
            print("Captured 06-streamlit-eu-ai-act-audit-log.png")

            # 7. Executive HTML CI Report (PASS)
            pass_url = (pass_reports / "llm-eval-dashboard.html").resolve().as_uri()
            page.set_viewport_size({"width": 1440, "height": 1120})
            page.goto(pass_url, wait_until="load")
            page.wait_for_timeout(600)
            page.screenshot(path=str(SCREENSHOTS_DIR / "07-executive-html-eval-report-pass.png"), full_page=True)
            print("Captured 07-executive-html-eval-report-pass.png")

            # 8. Executive HTML CI Report (Chaos Breach Simulation)
            breach_url = (breach_reports / "llm-eval-dashboard.html").resolve().as_uri()
            page.goto(breach_url, wait_until="load")
            page.wait_for_timeout(600)
            page.screenshot(path=str(SCREENSHOTS_DIR / "08-executive-html-eval-report-breach.png"), full_page=True)
            print("Captured 08-executive-html-eval-report-breach.png")

            # 9. FastAPI Swagger OpenAPI Specification UI
            page.set_viewport_size({"width": 1440, "height": 1020})
            page.goto("http://127.0.0.1:8094/docs", wait_until="networkidle")
            page.wait_for_selector(".swagger-ui", timeout=15000)
            page.wait_for_timeout(1200)
            page.screenshot(path=str(SCREENSHOTS_DIR / "09-fastapi-openapi-swagger.png"))
            print("Captured 09-fastapi-openapi-swagger.png")

            browser.close()
    finally:
        api_proc.terminate()
        st_proc.terminate()
        for proc in (api_proc, st_proc):
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

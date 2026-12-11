# REQ-A11Y-305: WCAG 2.2 Level AA Accessibility Compliance for Payment Confirmation Modal

- **Domain:** Digital Banking Frontend & Accessibility (European Accessibility Act / BFSG Germany 2025+)
- **Regulatory Reference:** WCAG 2.2 Level AA / EN 301 549 / Barrierefreiheitsstärkungsgesetz (BFSG)
- **Criticality:** `HIGH`

## Accessibility Acceptance Criteria
1. **Keyboard Focus Trap & Escape Handling (AC-A11Y-01 — WCAG 2.1.1, 2.1.2, 2.4.3):** When the SEPA Payment Confirmation Modal opens, keyboard focus MUST move deterministically to the modal heading or primary review control, cycle strictly inside the modal via `Tab` / `Shift+Tab`, and restore focus to the triggering `"Send Transfer"` button when closed via `Escape` or `"Cancel"`.
2. **Focus Not Obscured & Target Size (AC-A11Y-02 — WCAG 2.4.11, 2.5.8):** All interactive controls (`Confirm`, `Cancel`, `Edit Amount`) MUST render with a minimum interactive target size of `24x24 CSS pixels` and a visible focus indicator with contrast ratio `>= 3.0:1` that is never obscured by sticky cookie or chat banners.
3. **Color Contrast & Live Error Announcements (AC-A11Y-03 — WCAG 1.4.3, 3.3.1, 4.1.3):** Body text and validation errors MUST maintain a minimum contrast ratio of `4.5:1` (`3.0:1` for large text). Inline IBAN or limit validation failures MUST be announced automatically to screen readers (NVDA/VoiceOver) via `role="alert"` or `aria-live="assertive"` without losing input focus, and MUST NOT rely on red border color alone.

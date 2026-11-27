## Accessibility Audit: Bolo ASHA — ASHA worker mobile flow
**Standard:** WCAG 2.1 AA | **Date:** 2026-11-27 | **Method:** axe-core (Playwright, 5 screens), keyboard-only run, 320px + 200% text reflow, manual code review. Not yet tested with TalkBack/VoiceOver on a device.

### Summary
**Issues found:** 3 | **Critical:** 0 | **Major:** 1 | **Minor:** 2 — all fixed.

| # | Issue | WCAG | Severity | Fix |
|---|---|---|---|---|
| 1 | Marigold focus outline only 2.0:1 against paper | 1.4.11 Non-text contrast | 🟡 Major | Ink outline (11.4:1) with marigold halo |
| 2 | Keypad delete key had an English accessible name in Hindi UI | 3.1.2 Language of parts | 🟢 Minor | Localised via `ui.delete` |
| 3 | Decorative "▶" on clip buttons read aloud | 1.1.1 Non-text content | 🟢 Minor | `aria-hidden` |

### Colour contrast
| Element | FG | BG | Ratio | Pass |
|---|---|---|---|---|
| Body, values, controls | #22306B | #FBF6EC | 11.45 | ✅ |
| Missing / margin | #B5371F | #FBF6EC | 5.52 | ✅ |
| Needs-check (graphite) | #5E584D | #FBF6EC | 6.54 | ✅ |
| Pending amount | #7A5A00 | #FBF6EC | 5.93 | ✅ |
| Marigold | #E8A317 | #FBF6EC | 2.01 | fills/decoration only, never text |

### Already in place
Field status is always text + shape (stamp / pencil tick / blank line), never colour alone · prompt region is `aria-live="polite"` · all targets ≥ 48px (keypad 60px) · `lang`/`dir` set on `<html>` and on English fragments · reduced motion disables ring and stamp animation · speech is never required (text always shown).

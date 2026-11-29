# Bolo ASHA — Frontend Visual Reimplementation & Verification Report

**Date:** 2026-11-29  
**Scope:** Strictly frontend visual reimplementation of Bolo ASHA's 6 core ASHA worker views against the 6 approved laptop reference designs, preserving 100% of existing backend contracts, multilingual support (`bn`, `hi`, `en`), offline-first architecture, accessibility guarantees, and prior frontend fixes.

---

## 1. Executive Summary

- **6 core views reimplemented:** Language Selection, Worker Registration, Home Dashboard, My Visits, Incentives, and Profile & Settings — plus shared navigation bar, service status indicators, icons, tokens, and trilingual copy.
- **Strict scope honored:** Only 14 files under `frontend/` were edited. Zero modifications were made to backend code, AI/ML pipelines, database schemas, `.env`, `Dockerfile`, `docker-compose.yml`, or `.dockerignore`.
- **Two visual refinement iterations completed:** Every page was rendered live in headless Chromium, compared visually side-by-side against its reference image, refined in Iteration 2 for above-the-fold fit, copy precision, and contrast, and re-verified across all 3 languages and 10 viewports.
- **All checks green post-final edit:**
  - Vitest unit & component suite: **17 / 17 test files, 128 / 128 tests passed**
  - TypeScript strict check (`tsc --noEmit`): **0 errors**
  - Production build (`vite build`): **succeeded cleanly**
  - Playwright E2E & WCAG AA axe-core regression suite: **16 / 16 passed**
  - Multilingual & viewport verification matrix: **18 / 18 page × language views + 5 laptop + 5 mobile widths with 0 horizontal overflow and 0 console/page errors**
  - Credential-free Docker verification: **`docker compose config --quiet` valid, image built cleanly, `/api/health` returned `{"ok":true,"database":"ok"}`, and all 6 pages rendered with 0 errors and truthful service diagnostics without `.env` or API keys**

---

## 2. Exact Files Modified

| File | Summary of Changes |
|---|---|
| `frontend/index.html` | Updated inline pre-paint body background to sampled warm ivory `#fbf7f1`. |
| `frontend/src/styles/tokens.css` | Refined palette tokens sampled directly from the 6 reference JPEGs (`--bg: #fbf7f1`, `--ink: #24305a`, `--ink-hover: #1b2547`, `--ink-body: #2d3138`, `--marigold-deep: #855a07`, `--vermilion: #b03a24`, `--sage: #2b6434`, and `--tile-{indigo,saffron,sage,vermilion}`). |
| `frontend/src/components/Icons.tsx` | Added lightweight inline SVG icons (`ArrowRightIcon`, `MapPinIcon`, `InfoIcon`, `AlertTriangleIcon`, `CheckIcon`, `SettingsIcon`, `ExternalLinkIcon`, `CodeIcon`, `ActivityIcon`, `ChevronDownIcon`, `IdCardIcon`, `CloudUploadIcon`, `CoinsIcon`) with zero external icon dependencies. |
| `frontend/src/shared/copy.ts` | Added full Bengali (`bn`), Hindi (`hi`), and English (`en`) copy for page subtitles, registration labels/placeholders/capability strip, Home `"Start speaking"` CTA, Incentives explanations/CTA, and Profile/Diagnostics headers. |
| `frontend/src/components/AppNav.tsx` | Added `.top-nav-divider` subtle desktop separator between primary links and utility controls while preserving all existing `data-testid` and `data-nav` attributes. |
| `frontend/src/asha/ServiceStatus.tsx` | Added `CheckCircleIcon` for operational/`ok` states while preserving `serviceRows`, `data-testid="services"`, `data-service`, and `data-level`. |
| `frontend/src/asha/LanguageSelect.tsx` | Reimplemented Page 1: minimal top brand bar, centered `ASHA FIELD REGISTER` / `Bolo ASHA` masthead + saffron stitch, 3 equal horizontal cards (`বাংলা — Bengali`, `हिन्दी — Hindi`, `English — Indian English`) with Globe icon, vertical divider, and circular radio indicator with warm saffron hover/focus state, demo toggle, planned languages drawer, and `ANM Supervisor review` link. |
| `frontend/src/asha/WorkerSetup.tsx` | Reimplemented Page 2: left `← Back` action, warm saffron ID-card emblem with saffron sparks + title/subtitle, full-width saffron dashed stitch divider, white card containing only the 2 real inputs (`Your name *`, `Your village or area (optional)`), warm saffron informational callout, full-width navy `Continue →` CTA, and 4-icon capability strip (`Speak · Record · Save · Track incentives`). |
| `frontend/src/asha/VisitFlow.tsx` | Updated idle New Visit hero card (`New visit`, prompt subtitle, navy circular mic with saffron dashed ring, warm saffron `"Start speaking"` pill). Preserved active visit flow, readback, voice processing skeletons, and saved visit screen (including prior `"Illness reported"` removal and patient-identity/duration improvements). |
| `frontend/src/asha/AshaApp.tsx` | Reimplemented Page 3 Home composition: side-by-side compact Live + Services status strip on desktop, hid redundant status strip during Worker Registration, greeting + subtitle, 3-column icon-tile KPI grid (`Today's visits`, `Estimated earnings`, `Pending / check`) preserving `data-testid="earned"`, `"pending"`, `"incomplete"`, compact illustrative rate disclaimer strip (`data-testid="incentive-label"`), and compact `Recent visits` card. Wired `onStartVisit` to My Visits and Incentives. |
| `frontend/src/asha/MyVisits.tsx` | Reimplemented Page 4: compact `Recent visits` card for Home (`ClockIcon`, `View all →`, clean empty copy) and full `My Visits` screen with saffron clipboard tile, title/subtitle, search input, pill filters (`All`, `Complete`, `Needs checking`), dashed empty-state card with saffron halo/clipboard art and navy `New visit` CTA with saffron bottom accent, plus populated visit cards and detail drawer. |
| `frontend/src/asha/IncentiveLedger.tsx` | Reimplemented Page 5: date eyebrow + `Incentives` heading/subtitle, saffron-bordered 2-column `Estimated earnings` hero card (`₹` sage green amount + vertical divider + `Your incentive amount` explanation), 2-column `Possible from pending work` (sage check tile) and `Incomplete entries` (indigo document tile), non-redundant illustrative sample-rates disclaimer strip, populated scheme breakdown cards, and centered `Record a visit` CTA + hint. |
| `frontend/src/asha/ProfileView.tsx` | Reimplemented Page 6: saffron vertical accent bar + `Profile & Settings` heading/subtitle, 2-column `Your profile` (warm beige avatar, clickable Language row, truthful `• Live` / `• Demo` badge) and `App settings` (Change language, Leave demo when active, ANM Supervisor review `Open ↗`), truthful dynamic `Service health` banner (`is-ok` / `is-partial` / `is-down`), and expandable `Technical information (Diagnostics)` with alternating-stripe 7-service table (`data-service`, `data-level`). |
| `frontend/src/styles/register.css` | Laptop-first (`max-width: 66rem` / `1056px`) and mobile-responsive styling for all 6 redesigned pages while keeping startup screen, voice processing skeletons, active visit register, and ANM supervisor views intact. |

> **Note:** Running `npx playwright test` also refreshed the existing Playwright visual snapshots under `docs/screens/*.png`. `docs/HACKATHON_SUBMISSION_VERIFICATION.md` had pre-existing modifications before this task and was left untouched.

---

## 3. Design Tokens & Reusable Components Changed

### Core Visual Tokens (`frontend/src/styles/tokens.css`)
- **Canvas & Surfaces:** `--bg: #fbf7f1` (warm cream paper), `--paper: #ffffff`, `--paper-tint: #f8f4ed`, `--rule: #e6dfd3`, `--rule-strong: #d5ccbc`.
- **Brand Ink & Accents:** `--ink: #24305a` (primary navy), `--ink-hover: #1b2547`, `--ink-body: #2d3138`, `--ink-soft: #636b78`, `--marigold: #d9a441`, `--marigold-tint: #fdf4df`, `--marigold-deep: #855a07`.
- **Semantic Status & KPI Tiles:** `--sage: #2b6434`, `--sage-tint: #ebf3e8`, `--vermilion: #b03a24`, `--vermilion-tint: #fbece8`, `--tile-indigo: #edf0f8`, `--tile-saffron: #fdf3dc`, `--tile-sage: #ebf3e8`, `--tile-vermilion: #fbece8`.
- **Typography:** Preserved bundled self-hosted Noto Sans (Latin, Devanagari, Bengali) with explicit `lang` attributes (`bn`, `hi`, `en`) and `tabular-nums` for rupee amounts and counts.

### Reusable Components Updated
- `AppNav`: Single top navigation pill bar (`Bolo ASHA`, `Home`, `My Visits`, `Incentives`, `New visit` navy pill, vertical divider, `Change language`, `ANM Supervisor`, `Profile`) on desktop; fixed 5-tab bottom bar on mobile (`<= 767px`).
- `ServiceStatus`: Compact status bar + shared `serviceRows()` helper powering both the top status strip and the Profile diagnostics table.
- `Icons`: Pure inline SVG icon set matching the crisp 1.8px stroke style in the reference designs.

---

## 4. Page-by-Page Reference Comparison & Refinements

Before-state screenshots (`frontend/verification/before/`) and after-state screenshots (`frontend/verification/after/`) were captured at `1366×768` and compared side-by-side against each reference image.

| Page | Reference Image | After Screenshot(s) | Iteration 1 → Iteration 2 Visual Refinements |
|---|---|---|---|
| **1. Language Selection** | `media_1795967776473_a111a5c5.jpg` | `after/1-language-selection.png` | Tightened vertical masthead & card padding (`min-height: 4.35rem`) so all 3 equal `504×76px` cards, demo toggle, planned-languages accordion, and `ANM Supervisor review` footer fit cleanly inside `1366×768` (`footBottom: 720px <= 768px`). |
| **2. Worker Registration** | `media_1795967787094_b6380fe7.jpg` | `after/2-worker-registration.png` | Increased disabled `Continue →` button opacity from `0.55` to `0.76` for stronger navy visual weight matching the reference while still signaling disabled state before name input. |
| **3. Home Dashboard** | `media_1795967792093_939f4e20.jpg` | `after/3-home-dashboard.png`, `after/3-home-operational.png` | Tightened `.home-stack` spacing (`0.82rem`), hero card padding, and mic hero diameter (`7.6rem`) so `Recent visits` header and card enter the `1366×768` viewport cleanly (`recentTop: 681px`) instead of sitting below the fold (`879px`). |
| **4. My Visits** | `media_1795967757028_1e939a41.jpg` | `after/4-my-visits.png`, `after/4-my-visits-populated.png` | Matched saffron clipboard badge, search input, rounded pill filters, dashed empty card with saffron halo + sparks + navy `New visit` CTA with saffron lower accent; verified populated cards and visit detail drawer. |
| **5. Incentives** | `media_1795967771697_11c2e2f4.jpg` | `after/5-incentives.png`, `after/5-incentives-populated.png` | Eliminated duplicate English prefix `"Sample rates for illustration — Illustrative sample rates..."` while keeping full translated disclaimer in Hindi/Bengali and preserving `data-testid="incentive-label"`. |
| **6. Profile & Settings** | `media_1795967782518_edbfaee1.jpg` | `after/6-profile-settings.png`, `after/6-profile-operational.png`, `after/6-profile-settings-degraded.png` | Added non-breaking spaces (`\u00a0·\u00a0`) in the language row so `English · English` renders with clean spacing; verified both all-operational (sage banner) and degraded (amber banner) states truthfully. |

---

## 5. Mandatory & Unavoidable Reference Deviations

Per the engineering specification, the following reference-image errors and static mockup artifacts were intentionally NOT reproduced:

1. **Equal 3-language picker without extra confirmation click (Page 1):** Reference 1 erroneously omitted Bengali and added a `Continue` button. The implementation preserves **all 3 equal languages** (`বাংলা — Bengali`, `हिन्दी — Hindi`, `English — Indian English`) with identical card dimensions (`504×76px`) and single-click selection.
2. **No phone-number field (Page 2):** Reference 2 erroneously showed a `Phone number *` input. Because the backend worker schema has no phone field, only the real `Your name *` and `Your village or area (optional)` fields are rendered.
3. **No fake Notifications toggle (Page 6):** Reference 6 showed an unbacked `Notifications` switch. It was omitted so Profile & Settings contains only real working controls (`Change language`, `Leave demo` when in demo mode, and `ANM Supervisor review` `Open ↗`).
4. **Truthful dynamic service health & mode indicators (Pages 3 & 6):** Green `"Services ready"` / `"All services are working"` banners are rendered **only** when live `/api/capabilities` checks pass; when speech/LLM services are unavailable (e.g., credential-free Docker or offline), the UI truthfully renders amber/rose degraded alerts (`4 service checks need attention`) and row-level diagnostics.
5. **Dynamic user & session data (Pages 3–6):** Dates, worker names, visit counts, rupee amounts, and visit histories render dynamically from backend APIs and local state rather than hardcoded mockup values.
6. **Illustrative incentive disclaimer preserved (Pages 3 & 5):** Both the Home dashboard and Incentives page preserve `"Illustrative sample rates — not official NHM/government rates"` (`data-testid="incentive-label"`).
7. **Technical diagnostics remain in English (Page 6):** Consistent with existing `ServiceStatus.tsx` / `services.test.tsx` contracts, technical support diagnostics inside `<dl lang="en">` stay in English across `bn`, `hi`, and `en` UI modes.

---

## 6. Multilingual & Responsive Verification Matrix

### Multilingual Coverage (18 / 18 Views Verified)
All 6 pages were captured and verified at `1366×768` across all 3 languages (`0` horizontal overflow, `0` clipped text, `0` console/page errors):
- **Bengali (`bn`):** `frontend/verification/multilingual/bn/{1..6}-*.png`
- **Hindi (`hi`):** `frontend/verification/multilingual/hi/{1..6}-*.png`
- **English (`en`):** `frontend/verification/multilingual/en/{1..6}-*.png`

### Viewport Coverage (10 / 10 Viewports Verified, 0 Horizontal Overflow)
- **Laptop viewports verified:** `1280×800`, `1366×768`, `1440×900`, `1536×864`, `1920×1080`
- **Mobile widths verified:** `320px`, `360px`, `375px`, `390px`, `414px` (representative screenshots in `frontend/verification/mobile/360-*.png` and `390-*.png`)

---

## 7. Automated Testing, Build, Bundle Size & Docker Verification

### Unit Tests, TypeScript & Production Build (Post-Iteration 2)
| Check | Command | Result |
|---|---|---|
| Vitest unit & component tests | `cd frontend && npm test` | **PASS** — 17 / 17 files, 128 / 128 tests (1.50s) |
| TypeScript type check | `cd frontend && npx tsc --noEmit` | **PASS** — 0 errors |
| Production build | `cd frontend && npm run build` | **PASS** — built in 93ms |
| Playwright E2E + axe-core WCAG AA | `cd frontend && npx playwright test` | **PASS** — 16 / 16 tests (44.5s) |

### Production Bundle Size Comparison (Before vs After)
| Asset | Before (`dist/assets/`) | After (`dist/assets/`) | Delta |
|---|---:|---:|---:|
| Main CSS bundle (raw) | `68.02 kB` | `81.88 kB` (`index-vdD2UgSk.css`) | `+13.86 kB` |
| Main CSS bundle (gzip) | `18.18 kB` | `20.65 kB` | `+2.47 kB` |
| Main JS bundle (raw) | `369.61 kB` | `392.02 kB` (`index-lTMl2TBQ.js`) | `+22.41 kB` |
| Main JS bundle (gzip) | `113.34 kB` | `117.95 kB` | `+4.61 kB` |

*Zero new npm dependencies, zero external icon libraries, and zero external web fonts were added.*

### Credential-Free Docker Startup Verification
- **Config validation:** `docker compose config --quiet` exited `0` (zero edits to `Dockerfile`, `docker-compose.yml`, or `.dockerignore`).
- **Image build:** `docker build -t bolo-asha-ui-verify:latest .` succeeded in `4.2s` (Node 22 multi-stage `npm run build` + Python 3.12 runtime; `.dockerignore` excludes `.env`).
- **Runtime check (no `.env`, no API keys):** Started temporary container on `127.0.0.1:18085:8080` with `GEMMA_ENABLED=false`, `DATABASE_URL=sqlite:////data/bolo.db`, `DATA_DIR=/data` (avoiding conflict with the existing local server on port `8080`).
  - `GET /api/health` → `{"ok":true,"database":"ok"}`
  - `GET /` → served `assets/index-lTMl2TBQ.js` and `assets/index-vdD2UgSk.css`
  - Headless Chromium smoke flow through Language Selection (`বাংলা`, `हिन्दी`, `English`) → Worker Registration (confirmed no phone input) → Home Dashboard (confirmed illustrative disclaimer, 0 overflow) → My Visits → Incentives → Profile & Settings (confirmed no fake toggle, 7 diagnostic rows, truthful `"4 service checks need attention"` status) → **0 console errors, 0 page errors**.
- Temporary container and verification image were cleanly removed afterward.

---

## 8. Remaining Visual Discrepancies, Limitations & Unverified Items

- **Minor layout note on `1366×768` Home Dashboard:** On `1366×768`, the `Recent visits` header and top of the card appear above the fold (`y=681px`), while its lower border sits at `y≈796px` (~28px scroll) because the truthful illustrative incentive disclaimer bar is preserved between the KPI row and `Recent visits` (Reference 3 omitted that disclaimer). On `1280×800`, `1440×900`, `1536×864`, and `1920×1080`, the entire Home Dashboard fits without vertical scrolling.
- **Minor mobile scroll note (`390px`):** Because the fixed bottom navigation bar overlays the lower viewport edge, the bottom edge of the 3rd KPI card sits near the fixed nav at `y=0`; scrolling reveals all cards and `Recent visits` cleanly above `.app-main`'s bottom clearance padding.
- **Unverified environments:**
  - Physical low-end Android devices and real mobile Safari/Chrome touch interactions were not tested directly (verified via headless Chromium mobile emulation at `320–414px` and Playwright 200% zoom reflow tests).
  - Live microphone hardware audio capture and native TTS speaker playback were not tested in headless Chromium (covered by existing mocked Vitest audio/STT/TTS unit tests in `mic.test.tsx`, `speech.test.tsx`, `wav.test.ts`, and `visitflow-stt-errors.test.tsx`).

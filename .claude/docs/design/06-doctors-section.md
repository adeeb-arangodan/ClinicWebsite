# Plan: "Our Doctors" section

Implements `.claude/docs/spec/doctors-section-spec.md` (section numbers below refer to it). Follows plans 02-05: database-driven content edited in Django admin, server-rendered `/` and `/ar/`, cached builder with signal invalidation, `DatabaseError` never breaks the page, no `prefers-reduced-motion` rule.

## Context
The page has a hard-coded `SITE['doctors']` list rendered by `partials/section_doctors.html` and also used for JSON-LD in `views.py` (lines ~119 and ~131). This work replaces it with database models (departments, doctors, weekly / seasonal / override schedules), a pure schedule resolver, and a section with department chips, an "On duty today" toggle, a slider and a "View all" grid. The detail page is out of scope (the card's "More details" falls back to WhatsApp).

## Decisions taken as defaults (change later if answered differently)
- Open questions use the spec's stated defaults: one department per doctor, week starts Saturday, rollover `00:00`, no fallback to regular for a missing weekday, periods must not overlap, no JS refresh at rollover, Enquire shown when OFF today, 5-query budget = section data only.
- `ClinicContact` is gone: new `DoctorsSettings` singleton; default number from `default_whatsapp()`.
- Photos: seed doctors keep the existing `static/img/doctors/doctor-*.jpg` placeholders; uploads go through `imaging.make_variants` (480/800 px, AVIF/WebP/JPEG). The "Safa Docs" folder is unknown, so `import_doctor_photos <folder>` takes a path.
- Arabic text is a draft for native review. Seed schedules and qualifications are placeholders (qualification marked TODO).
- The resolver is pure Python (no Django imports) and the cache holds raw data only; resolution happens at render time.
- Build order is bottom-up so each step is testable on its own: resolver, models, builder, template, CSS/JS, admin, seed.

## Steps

### 1. Pure resolver and formatter (`landingpage/schedule.py`, new)
- Dataclasses `Slot`, `DayRule`, `Override`, `Period`, `Result`; constants `WORKING/OFF/NOT_SCHEDULED/UNKNOWN`.
- `schedule_date(now_utc, rollover, tz='Asia/Riyadh')`, `resolve(doctor_id, rules, periods, overrides, d)` and `_day`, `is_on_duty(result)` exactly as in spec section 5 pseudo-code.
- `validate_day_slots(...)` helper used by admin and model `clean()`: max 3 working slots, `end != start`, off and working not mixed on one day, week-timeline overlap check modulo `7*1440` (overnight slots belong to the start weekday).
- `format_slots(slots, lang)` returns a list of `(range_text, overnight)` pairs: English 12-hour ("9 AM", "9:30 AM", "12 PM", "12 AM"), Arabic ص/م with Arabic-Indic digits via `infostrip.arabic_digits`. Kept pure so formatting is unit-testable; the template wraps each range in `<bdi dir="ltr">` and adds the "(+1 day)" marker outside.

### 2. Models and migration 0007 (`landingpage/models.py`)
- `Department`, `Doctor`, `SchedulePeriod`, `DoctorScheduleSlot`, `ScheduleOverride` (+ M2M doctors), `ScheduleOverrideSlot`, `DoctorsSettings` with the fields in spec section 4.
- `Doctor`: `clean()` requires Arabic name/qualification when published; `whatsapp_number` normalised by `normalize_whatsapp`; `save()` generates photo variants (reuse the `Slide` pattern with `imaging.make_variants`, files under `MEDIA_ROOT/doctors/<slug>-<width>.<ext>`) and removes old variants on photo change; delete removes variants. Photo validator: ratio 0.8 +/- 0.05, min 800x1000, max 5 MB.
- `SchedulePeriod.clean()`: `date_to >= date_from`, no overlap with other active periods.
- Slot models `clean()` call `schedule.validate_day_slots`; admin inline formset `clean()` validates all rows of the doctor together (cross-row overlap and the max-3 rule).
- `DoctorsSettings`: forced `pk=1`, cached `get_solo()` (key `doctors_settings`), `schedule_rollover` limited to 00:00-06:00, `week_starts_on` choices.
- Signals: post_save/post_delete on all seven models plus the existing `InfoSlot` hook delete `doctors_raw:en`, `doctors_raw:ar` (and `doctors_settings` for the singleton).
- `makemigrations` -> `0007_doctors_schema`.

### 3. WhatsApp helper refactor (`landingpage/serviceenquiry.py`)
- Extract `build_wa_link(number, message)` (`https://wa.me/<number>?text=` + `quote(message, safe='')`); `_build` calls it. Existing 31 tests must still pass unchanged.
- `default_whatsapp()` stays here; Doctors imports both.

### 4. Builder (`landingpage/doctors.py`, new)
- `_load_raw(lang)` (cached `doctors_raw:<lang>`, 3600 s): up to five queries per spec section 15; converts rows to the resolver dataclasses plus plain dicts for display fields (localised names, qualification, note, photo srcset data, department slug and label). `DatabaseError` logged, returns `None`.
- `get_doctors_section(lang, ui, now=None)`: loads raw data and `DoctorsSettings`, computes `schedule_date` once, runs `resolve` per doctor, builds card contexts: `name` (with Dr./د. prefix), `department`, `qualification`, `times` (from `format_slots`) or status text (Off today / Not scheduled / Please confirm), `note`, `on_duty` flag, `enquire_href` (own number else `default_whatsapp()`, hidden when none), `details_href` and `details_external` (switch from `detail_pages_enabled`; WhatsApp link when off).
- Chips: active departments with at least one published doctor, ordered by `sort_order`. Returns `None` when no published doctors.
- Message template from `UI[lang]['doctor_wa_message']` with `{doctor}`, `{department}`, `{speciality}` replaced by `str.replace`.

### 5. View, UI strings, JSON-LD (`landingpage/views.py`)
- Add to `UI['en']` / `UI['ar']`: all strings from spec section 11 (labels, statuses, count text, arrows, empty state, view all / show less, weekday names, `doctor_wa_message`, "Dr." prefix).
- `index()` adds `'doctors_section': get_doctors_section(lang, UI[lang])`.
- Replace the JSON-LD use of `SITE['doctors']` with published doctors from the same cached raw data (physician names and specialities). If no doctors, omit the list. Remove `'doctors'` from `SITE` once nothing reads it.

### 6. Template (`partials/section_doctors.html`, new `partials/doctor_card.html`)
- Rewrite per spec section 13: `<section id="doctors" aria-labelledby lang dir>`, eyebrow, H2, subtitle, `.dr-controls[hidden]` (chips `<button aria-pressed>`, labelled checkbox, `role="status"` live region), `.dr-slider` with prev/next arrows (`hidden`), `ul.dr-track > li.dr-card` with data attributes, `.dr-empty[hidden]`, `.dr-viewall[hidden]`.
- Card: `<picture>` AVIF/WebP/JPEG `srcset`/`sizes`, explicit `width="800" height="1000"`, first four `loading="eager"`, rest `lazy`; static silhouette placeholder when there is no photo (keep the three existing static images for the seed). Times wrapped in `<bdi dir="ltr">`; display note only when non-empty; buttons as in section 9; Enquire/More details external links use `target="_blank" rel="noopener noreferrer"`.
- `index.html` keeps the include in the same position; `base.html` links `doctors.css` and `doctors.js` (deferred) inside `{% if doctors_section %}`. Section omitted entirely when `doctors_section` is `None`; navbar `#doctors` link stays.

### 7. CSS (`static/css/doctors.css`, new)
- Variables on `.doctors` (spec section 3); chips row with horizontal scroll and snap; card, photo 4:5 box (no CLS), department text `#08795c` for AA contrast; buttons (gradient primary, outline secondary); arrows 44px circles at inline start/end, mirrored in RTL via `--dr-dir`/`--dr-flip`.
- Slider: `overflow-x: auto; scroll-snap-type: x mandatory`; 1 (85% width) / 2 / 4 visible at < 576 / 576-991 / >= 992 px. Grid mode (`[data-mode="grid"]`): wrapped 1/2/4 columns, arrows hidden.
- Hover per section 8: chip lift 2px + tint, card lift 4px + deeper shadow + photo scale 1.03, button lift + arrow nudge. Logical properties only. No `prefers-reduced-motion` anywhere. Eyebrow `text-transform: none; letter-spacing: 0` under `[lang="ar"]`.

### 8. JavaScript (`static/js/doctors.js`, new, < 4 KB, no framework)
- On load: remove `hidden` from controls; compute arrow visibility. Chip click sets `aria-pressed`, filters cards; checkbox filters by `data-on-duty-today`; both combine (AND). Non-matching cards get `hidden` and `inert` only after the first filter action. Update live-region count and empty state; "Clear filters" button.
- Slider arrows: `scrollBy({left: dir * cardWidth, behavior: 'smooth'})` with `dir = -1` for next in RTL; disabled state at the ends handled with a normalised `scrollLeft` (negative in RTL). Filter change scrolls to the start.
- "View all" toggles `data-mode` slider/grid, `aria-expanded`, label (View all / Show less); focus stays on the button.
- No-JS: controls stay hidden, all cards visible in the scrollable row.

### 9. Admin (`landingpage/admin.py`)
- `DepartmentAdmin`, `SchedulePeriodAdmin`, `DoctorsSettingsAdmin` (no add/delete).
- `DoctorAdmin`: list with thumbnail, `list_editable` published/order, filters, slug prepopulated, EN/AR side by side, `DoctorScheduleSlotInline` (TabularInline, ordered by period, week order from settings, `sort_order`) with a formset using `validate_day_slots`.
- Actions: "Copy this day's slots to other days" and "Copy regular schedule into a period" (intermediate pages).
- `ScheduleOverrideAdmin`: `filter_horizontal` doctors, `ScheduleOverrideSlotInline`, `SimpleListFilter` Upcoming (default) / Expired / All, warnings (not errors) for ranges over 60 days and overlapping overrides for one doctor and date.
- Bulk delete removed; delete superuser-only. Extend (or recreate) the idempotent "Clinic editors" group command with add/change/view on these models if the user wants it; not run automatically.

### 10. Seed migration 0008 (`0008_seed_doctors`)
- 7 departments (EN/AR), 4 doctors (Mohammed Kamal, Mohammed Salim Khan, Regi Kurian, Sajith Mohanan), published, placeholder qualifications ("TODO: ..."), static photo fallback.
- Sample schedules from spec section 12: Kamal regular split duty; Salim Khan regular 4-9 PM plus an active period "Ramadan (placeholder dates)" 2027-02-08 to 2027-03-09 with 10 PM-2 AM overnight; Regi Kurian override off 2026-12-10 to 2026-12-20; Sajith no schedule.
- Skips if rows exist; reverse is a no-op. Optional `import_doctor_photos <folder>` management command matching `<slug>.jpg|png|webp`.

### 11. Tests
- `landingpage/test_schedule.py`: pure unit tests for the 17 cases in spec section 18 (resolver, rollover, overnight, period/override precedence, boundaries, formatting, slot validation).
- `landingpage/tests.py` integration: seed render EN/AR (4 cards, Arabic digits and weekday text), WhatsApp URLs match the spec samples, number resolution (own, default, none hides Enquire), `detail_pages_enabled` switch, `data-on-duty-today` values with a fixed `now`, unpublished doctor absent from HTML, cache invalidation per model (including `InfoSlot` default number), cold query count <= 5 data queries and warm 0, `DatabaseError` leaves the page 200 without the section, JSON-LD no longer reads `SITE['doctors']`, markup (ids, `aria-labelledby`, H3 per card).
- Existing 31 tests must still pass.

### 12. Docs
Append "Update" notes to the spec when decisions change; add `06-doctors-section.md` (this file) to the plans list.

## Critical files
New: `landingpage/schedule.py`, `landingpage/doctors.py`, `partials/doctor_card.html`, `static/css/doctors.css`, `static/js/doctors.js`, `landingpage/test_schedule.py`, migrations `0007_*` and `0008_*`.
Changed: `landingpage/models.py`, `landingpage/admin.py`, `landingpage/views.py`, `landingpage/serviceenquiry.py`, `partials/section_doctors.html`, `templates/index.html`, `templates/base.html`, `landingpage/tests.py`.

## Reuses
`imaging.make_variants/remove_variants`, `whatsapp.normalize_whatsapp`, `serviceenquiry.default_whatsapp`, `infostrip.arabic_digits`, the cache/signal/`DatabaseError` pattern from `infostrip.py` and `serviceenquiry.py`, `lang`/`dir` context, Bootstrap `.container` and `.visually-hidden`, existing admin `list_editable` and singleton patterns.

## Verification
1. `py manage.py makemigrations`, `migrate`, `check`, `test` (existing 31 plus new tests pass).
2. Admin check: add a doctor, split and overnight slots, a period, a clinic-wide override; invalid overlaps (Fri 10 PM-2 AM vs Sat 1 AM-5 AM, Sunday vs Monday wrap) are rejected; changes show after reload.
3. Test client `/` and `/ar/`: 4 cards, today's schedule text per state, WhatsApp hrefs equal the spec samples.
4. Headless Chrome (puppeteer-core, emulate `prefers-reduced-motion: no-preference`, forward-slash Chrome path): screenshots at 1400, ~800 and ~375 px for both languages compared with `Capture.PNG`; chips filter, "On duty today" combines with chips, slider arrows move one card (RTL mirrored), "View all" grid has no horizontal scroll, hover lifts measured, CLS 0.
5. Lighthouse accessibility >= 95 on `/` and `/ar/`; keyboard pass; script under 4 KB; `grep prefers-reduced-motion doctors.css` is empty.
6. Rollover check with an injected `now` (Sat 00:30, rollover 04:00 shows Friday's overnight shift).
7. Do not commit unless asked; stop any test server afterwards.


## Update (as built)
- Seed doctors use the neutral silhouette `static/img/doctors/placeholder.svg` (not the three old stock photos, which are now unused). Photos come from admin uploads.
- Settings texts, rollover, detail-page flag and the default WhatsApp number are part of the cached raw data, so a warm cache needs 0 queries and a cold one 7 (5 section queries + settings + default number).
- Admin code lives in `landingpage/admin_doctors.py` (imported by `admin.py`); both copy actions are on the Doctor list.
- Test counts: 87 (29 pure resolver tests in `test_schedule.py`). Headless Chrome check: 4/2/1 layout, filters, on-duty toggle, View all grid, hover lifts, RTL arrows, CLS 0, no horizontal page scroll at 375/800/1400. Fixed during checks: visually hidden hints widened the page (cards are now `position: relative`).
- Not done: "Clinic editors" group command, `import_doctor_photos` command (folder location unknown), Lighthouse run.

## Update: slimmer `DoctorsSettings` (migration 0012)
All section text (eyebrow, heading, subtitle, labels, disclaimer) is hard-coded in `UI` (`views.py`); the settings model no longer has text fields or `detail_pages_enabled` (now the constant `DETAIL_PAGES_ENABLED` in `doctors.py`). It keeps `schedule_rollover` and `week_starts_on` and gains `enquiry_whatsapp`. Enquire number order: the doctor's own number, then `enquiry_whatsapp`, then the Info strip default (`default_whatsapp()`).

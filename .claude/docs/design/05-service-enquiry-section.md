# Plan: "Choose your service" quick-enquiry section

Implements `.claude/docs/spec/service-enquiry-section-spec.md`. Follows plans 02-04 (database-driven content in Django admin, server-rendered, `/` and `/ar/`, cached builder with signal invalidation, DB errors never break the page).

## Context
A rounded card directly under the info strip shows a heading, subtitle, "QUICK ENQUIRY" pill and a grid of service buttons. Each button is a plain `wa.me` link with a pre-filled, URL-encoded message in the page language. Items live in the database (`ServiceEnquiryItem`); each may have its own WhatsApp number, otherwise the default from a new `ClinicContact` singleton is used. No JavaScript.

## Decisions taken as defaults (change later if answered differently)
- `ClinicContact` does not exist yet: create it new. It holds the default WhatsApp number and the section texts (spec 4.2). `SITE` dict and `InfoSlot` stay untouched.
- Default WhatsApp number starts **blank** in the seed. Until staff fill it in admin, items without their own number are omitted and the section does not render. (Spec Q1: placeholder `966566331262` is only used in tests.)
- Cache: Django default cache (LocMem), 3600 s, same as the info strip.
- Arabic names and texts are drafts marked for native review.
- No navbar link and no click tracking (spec Q6, Q7 defaults).
- The seed is a **data migration** (spec) rather than a management command, so a fresh `migrate` loads the 9 items.

## Steps

### 1. Number helpers and models (`landingpage/models.py`)
- `normalize_whatsapp(raw)` and `validate_whatsapp(raw)` (small module `landingpage/whatsapp.py`, new): reject letters or characters other than `+ space - ( )`; strip non-digits; drop leading `00`; convert Saudi local `05xxxxxxxx` to `9665xxxxxxxx`; require 8-15 digits and no leading `0`. Returns the normalised digits.
- `ClinicContact` singleton: `whatsapp_number` (blank ok), `service_heading_en/ar`, `service_subtitle_en/ar`, `service_badge_en/ar` (all blank = fall back to `UI` defaults). `save()` forces `pk=1` and normalises the number; `get_solo()` classmethod (cached under `clinic_contact`, creates the row if missing); `clean()` runs the number validator.
- `ServiceEnquiryItem`: `name_en`, `name_ar` (blank), `whatsapp_number` (blank), `message_en`, `message_ar` (blank, max 300), `sort_order`, `is_active`, `updated_at`; `ordering = ['sort_order', 'id']`.
  - `clean()`: `name_ar` required when active; number validated; messages: only `{service}` placeholder allowed (regex over `{...}`), no `http://`/`https://`, no newlines.
  - `save()` normalises the number.
  - `effective_whatsapp_number(default)` returns `self.whatsapp_number or default or None` (the only fallback logic).
- Signals: post_save/post_delete on both models delete `service_section:en`, `service_section:ar`, `clinic_contact`.
- `makemigrations` creates `0003_clinic_contact_service_enquiry`.

### 2. Seed data migration (`0004_seed_service_enquiry`)
`RunPython`: create `ClinicContact(pk=1)` with blank number and the spec's heading/subtitle/badge in EN and AR; create the 9 items in order (spec section 7 table), blank numbers, `is_active=True`. Skips if rows already exist; reverse is a no-op.

### 3. Builder (`landingpage/serviceenquiry.py`, new; modelled on `infostrip.py`)
- `get_service_section(lang, ui)`: `cache.get('service_section:<lang>')`; on a miss, in a `try/except DatabaseError` (log with `logger.exception`, return `None`, do not cache):
  - `contact = ClinicContact.get_solo()`; one query for active items.
  - For each item: `number = item.effective_whatsapp_number(contact.whatsapp_number)`; skip when `None`. Label = `name_<lang>` (fall back to `name_en`). Message = `message_<lang>` or `ui['wa_message']`, with `.replace('{service}', label)`; `href = f"https://wa.me/{number}?text={quote(message, safe='')}"`.
  - Return `None` when no items remain; otherwise `{heading, subtitle, badge, items:[{label, href, slug}]}` where texts come from `ClinicContact` for the language or the `UI` fallback.
  - Cache the result (and cache `None` as a sentinel so empty sections do not re-query each request; sentinel cleared by the same signals).
- `slug` = `slugify(name_en)` for the `data-service` attribute.

### 4. UI strings and view (`landingpage/views.py`)
- `UI['en']` / `UI['ar']`: `wa_message` (`Hello, I would like to enquire about {service}.` / `مرحباً، أود الاستفسار عن {service}.`), `opens_whatsapp` (`opens WhatsApp in a new tab` / Arabic draft), `service_heading`, `service_subtitle`, `service_badge` defaults.
- `index()` adds `service_section = get_service_section(lang, ui)` to the context.

### 5. Template (`templates/partials/section_service_enquiry.html`, new)
Structure exactly as spec section 10: `{% if service_section %}` wrapper, `<section id="service-enquiry" aria-labelledby>`, H2, subtitle, badge, `ul.se-grid > li.se-item > a.se-btn[target=_blank][rel="noopener noreferrer"]` with `.se-label`, visually-hidden hint, inline SVG arrow (`aria-hidden`). `lang`/`dir` repeated on the section. Included in `index.html` right after `{% include "partials/info_strip.html" %}`. In `base.html`, link `css/service-enquiry.css` inside `{% if service_section %}` (needs a block or the same context check used for Swiper).

### 6. CSS (`static/css/service-enquiry.css`, new)
- `:root` variables listed in spec section 3; card, header flex row (wraps and stacks under 576px), badge, grid (1 / 2 / 4 columns at the spec breakpoints), button (min-height 56px, 52px on mobile), arrow.
- Hover and `:focus-visible`: `translateY(-2px)`, stronger shadow and border, arrow nudge by `calc(2px * var(--se-dir))` with `--se-dir: -1` under `[dir="rtl"]`; 180 ms; `:active` settles back; focus ring 3px outline.
- `@media (prefers-reduced-motion: reduce)`: no transform, colour change only (site-wide always-on animation rule does not apply; the site's override block in `site.css` targets Bootstrap and the carousel, so check it does not touch `.se-*`).
- RTL: arrow `scaleX(-1)`; Arabic: `text-transform: none; letter-spacing: 0` on `.se-badge` and `.se-btn`.
- Logical properties only; heading area `min-block-size` for two lines.

### 7. Admin (`landingpage/admin.py`)
- `ServiceEnquiryItemAdmin`: `list_display` (name_en, name_ar, `number_used`, is_active, sort_order, updated_at), `list_editable` (is_active, sort_order), search, `list_filter`, `fields` with EN/AR side by side, help texts from spec section 8, `number_used` shows the effective number, grey "Uses default (...)" or red "No number - hidden on site" (reads `ClinicContact.get_solo()` once per page via `get_queryset`/cache), `message_user` warning when more than 12 active (save and changelist), bulk delete removed, single delete superuser only.
- `ClinicContactAdmin`: no add/delete, single row, number help text.
- Staff group: a data migration or a small management command `setup_clinic_editors` creating the "Clinic editors" group with add/change/view on `ServiceEnquiryItem` and change/view on `ClinicContact` (kept idempotent; not run automatically on login).

### 8. Tests (`landingpage/tests.py`)
- Resolution table: own number, default only, neither (item omitted), all omitted (section absent, page 200).
- Encoding: URL 3 from the spec; decoded `text` equals `Hello, I would like to enquire about Family & children.`; `%26` present; Arabic message encodes to the spec's URL 2.
- Language: `/` uses English names/message, `/ar/` Arabic; `name_ar` missing falls back safely; custom `message_<lang>` used when set.
- Normalisation and validation: accepted formats normalise to `966566331262`; letters, 7 digits, 16 digits, leading `0` rejected; unknown placeholder, over 300 chars, URL in message, inactive/active `name_ar` rule.
- Cache: cold `assertNumQueries(2)` (items + singleton), warm 0; saving an item or `ClinicContact` (default number change) refreshes both languages.
- DB error: patched to raise `DatabaseError`; page 200 without the section.
- Markup: section id, `aria-labelledby`, H2, `target`/`rel` attributes, one `<li>` per item, all hrefs in the HTML.
- `normalize_whatsapp` unit tests.

### 9. Docs
Update spec section 4.2 once the default number and Arabic wording are confirmed; add the new files to this plan's "Critical files" if the list changes.

## Critical files
`landingpage/models.py`, `landingpage/whatsapp.py` (new), `landingpage/serviceenquiry.py` (new), `landingpage/views.py`, `landingpage/admin.py`, `landingpage/templates/partials/section_service_enquiry.html` (new), `landingpage/templates/index.html`, `landingpage/templates/base.html`, `landingpage/static/css/service-enquiry.css` (new), `landingpage/tests.py`, migrations `0003_*` and `0004_*` (new).

## Reuses
Cache/signal/`DatabaseError` pattern and `UI` language handling from `landingpage/infostrip.py` and `views.py`; admin patterns (`list_editable`, singleton-style permissions) from `landingpage/admin.py`; Bootstrap `.container` and `.visually-hidden`; the existing `lang`, `dir` context values.

## Verification
1. `py manage.py makemigrations`, `migrate`, `check`, `test` (all existing 14 plus the new tests pass).
2. In admin set the default number on `ClinicContact`; test client `/` and `/ar/` return 200 with 9 `wa.me` links, correct encoding, and the `/ar/` labels and message in Arabic.
3. Admin: add, edit, reorder, deactivate an item and give one its own number; each change shows on reload (cache invalidated); blank the default number and items without their own number vanish; remove all and the page still renders.
4. Headless Chrome screenshots at 1400px, ~800px and ~375px for `/` and `/ar/`: 4/2/1 columns, last row start-aligned, mirrored RTL, arrow glyph mirrored; compare with `service.PNG`.
5. puppeteer-core: hover/focus lift is about 2px over about 180 ms, and zero movement with reduced motion forced; CLS 0 via `PerformanceObserver`.
6. Lighthouse (`npx lighthouse`) accessibility >= 95 on both pages; keyboard pass (Tab order, visible focus ring); contrast check of label, accent and pill colours.
7. Real device check that a tap opens WhatsApp with the message pre-filled.
8. Do not commit unless asked; stop any test server afterwards.


## Update (decision after review)
`ClinicContact` was **removed** (migration `0005_remove_clinic_contact`). The default WhatsApp number is now the first number of the Info strip **Phone** slot (`InfoSlot` key `phone`), read by `default_whatsapp()` in `landingpage/serviceenquiry.py` and normalised to digits with country code. A per-item `whatsapp_number` still overrides it. Section heading, subtitle and badge are fixed in the `UI` dict (no longer editable in admin). Saving an item or an info strip slot clears the section cache. Sections above that mention `ClinicContact` are superseded by this note.

**Later change:** the Info strip now has its own **WhatsApp** slot (`InfoSlot` key `whatsapp`, migration `0006`). `default_whatsapp()` uses it first (even when the slot is disabled in the strip) and falls back to the Phone slot.

**Later change:** the hover lift now also plays when the OS asks for reduced motion (site-wide decision; Windows "animations off" was hiding it). Section 11 reduced-motion rule is superseded.

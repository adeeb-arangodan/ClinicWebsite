# Departments section and location fix: implementation plan

Status: plan, nothing implemented. Spec: `.claude/docs/spec/departments-section-spec.md` (read it first). Two parts, done in this order: **A** location fix (Riyadh, not Makkah), **B** Departments section. Each part is a separate commit.

## 0. Findings that change the spec

1. **A `Department` model already exists** (`models.py` ~267, Doctors section: `name_en`, `name_ar`, `slug` unique, `sort_order`, `is_active`; admin in `admin_doctors.py`; doctors point to it with `PROTECT`; slug drives the Doctors filter chips; chips only exist for departments that have doctors; `is_active=False` removes the chip). The spec said "new model `Department`": that would clash. **Decision: extend the existing model** (this is also what "use department model" meant). No new table, no data copying; migration `0015` only adds fields.
2. `is_active` already means "has a filter chip" for Doctors, so it cannot also mean "has a card". Add a separate flag **`show_in_services`** (card visibility). Existing rows get `False` in the schema migration; the seed migration switches on the right ones. New rows default to `True`.
3. Doctors-only departments such as "Senior Medicine Specialist", "General Physician", "Pathologist" are job titles, not departments: they stay `show_in_services=False`.
4. The old `slug` is already used by the Doctors chips; it stays editable (as today, auto-filled from the name, `prepopulated_fields`). The spec's "read-only after create" is dropped to avoid changing chip behaviour; the future department URL uses the slug as it is.
5. Departments without an Arabic name are allowed today (`name_ar` blank). Keep that for the Doctors side; the card rules (Arabic required) apply only when `show_in_services` is on, enforced in `Department.clean()`.
6. Cache: the Doctors receiver (`models.py` ~529) already clears the doctors cache when a `Department` changes. Add the departments cache key to the same signal (one more key, or a new receiver) so both stay fresh.

## A. Location fix (Riyadh)

Clinic name "Safa Makkah" stays everywhere; only place references change.

| File | Change |
|---|---|
| `landingpage/views.py` `SITE` | `city` Riyadh, `region` Riyadh Province, `geo` placeholder Riyadh centre 24.7136 / 46.6753, `map_embed_url` and `directions_url` rebuilt from those coordinates (TODO comment: replace with the exact clinic location) |
| `views.py` `SITE['services']` | removed in part B (texts mention Makkah) |
| `views.py` FAQ | "Where is the clinic located in Riyadh?" |
| `views.py` `PAGE` | title "Polyclinic in Riyadh \| Safa Makkah Polyclinic 2", description, h1 use Riyadh |
| `views.py` Arabic strings | any Arabic page title/description/h1 that names مكة المكرمة as the place becomes الرياض (the clinic name صفا مكة stays) |
| `templates/index.html` lines 25, 30 | og/twitter image alt: "polyclinic in Riyadh" |
| `management/commands/seed_carousel.py` | Arabic title/description/h1 and image alts: "مكة المكرمة" / "in Makkah" become Riyadh (الرياض); it only seeds when empty, so this affects new installs |
| Dev/production DB carousel rows | data: after the change list slides whose alt text still says Makkah (`py manage.py shell` query) and tell the user to edit them in the admin; do not rewrite production data silently |
| `tests.py` lines 25, 136, 139 | `InfoSlot` test values "Makkah" are only sample text for the location slot; change to "Riyadh" for consistency; add a test that the rendered EN and AR home pages contain no "in Makkah" / "المكرمة" place text and that JSON-LD `addressLocality` is Riyadh |
| Templates reading `site.city` (footer, about, contact, packages none) | no edit: they follow `SITE` |
| `.claude/docs/**` | replace Makkah place mentions with Riyadh where they describe the location |

Verify: grep `Makkah|مكة` leaves only clinic-name occurrences; page renders; tests pass.

## B. Departments section

### B1. Model (extend `Department`, `models.py`)

New fields (all `blank=True` unless stated), migration `0015_departments_schema` (generated; the `show_in_services` default for existing rows is `False` via `AddField` default plus `AlterField`, or a `RunPython`):

- `main_description_en`, `main_description_ar` (CharField 200)
- `sub_description_en`, `sub_description_ar` (TextField, max 8000 via validator; paragraphs split on blank lines)
- `icon` (choices from `DEPARTMENT_ICONS`, default `heart`), `accent` (choices from `DEPARTMENT_ACCENTS`, blank = by position)
- `whatsapp_number` (CharField 15, normalised by `normalize_whatsapp`)
- `image` (ImageField, `upload_to='departments/originals/'`, validator `validate_department_image`: PNG/JPEG/WEBP via `LOGO_FORMATS`, max 2 MB, min width 1200), `image_alt_en`, `image_alt_ar` (CharField 160)
- `show_in_services` (Boolean, default True)

Methods and hooks:
- `clean()`: when `show_in_services` is on: `name_en`, `name_ar`, `main_description_en/ar` required; image set requires `image_alt_en` (and `image_alt_ar` when the department is shown); whatsapp normalised and validated (same pattern as `HealthPackage.clean`).
- `save()`: keep the slug auto-fill but make it unique like `HealthPackage._unique_slug` (the current `slugify` alone can collide); normalise the number; build image variants through a generalised `imaging.make_ad_variants(src, dest_stem, widths)` (widths `(800, 1600)`, `webp` + `jpg`, stem `departments/<slug>`); remove old variants when the image is replaced, cleared or the slug changes. Reuse the exact pattern in `HealthPackage.save`.
- `image_stem()`, `image_urls()` for the future page; `sub_paragraphs(lang)` (language, else English; split on blank lines; strip; drop empties).
- `post_delete` receiver removes image files and variants (`_delete_package_files` pattern).
- Cache key `departments_raw:<lang>` added to the existing `Department`/`InfoSlot` receivers so changes clear it.

Constants in `models.py`: `DEPARTMENT_ICONS` (heart, sparkle, person-hand, stethoscope, tooth, baby, skin-droplet, pregnancy, flask, x-ray, pill, eye-glasses, certificate, ambulance, calendar), `DEPARTMENT_ACCENTS` (green, blue, orange, purple, rose, teal).

### B2. Builder `landingpage/departments.py` (new, pattern of `packages.py`)

- `DEPARTMENT_PAGES_ENABLED = True` (TODO: details page `/departments/<slug>/` is not built, the link 404s; set False to hide).
- `_raw(lang)`: cached rows (`show_in_services=True`, ordered `sort_order, id`), 3600 s, fields: slug, name, main description, icon, accent, image urls + alt, `sub_paragraphs`; no WhatsApp link here.
- `get_departments_section(lang, ui)` returns `{eyebrow, heading, subtitle, cards, count, position_template}` or `None` (nothing active or `DatabaseError`). Each card: `slug`, `name`, `description`, `icon`, `accent` (explicit or by position cycle), `url` (`/departments/<slug>/` or `/ar/departments/<slug>/` when enabled, else `''`), `more_aria`, `whatsapp` (own number, else `default_whatsapp()`; resolved at render time, not shown), `image`, `sub_paragraphs` (not rendered).
- Subtitle fills `{clinic}` and `{city}` from `SITE` and the Arabic names from `UI`.

### B3. Strings (`UI` in `views.py`, EN and AR)

`dp_eyebrow`, `dp_heading` ("Our Medical Services" / "خدماتنا الطبية"), `dp_subtitle`, `dp_more`, `dp_more_aria`, `dp_view_all`, `dp_show_less`, `dp_slider_label`, `dp_prev`, `dp_next`, `dp_position` (exact text in the spec section 2). Remove `SITE['services']`. `views.py` passes `'departments_section': get_departments_section(lang, UI[lang])`; the old `site.services` loop and `section_services.html` are replaced.

### B4. Templates and static

- Delete `partials/section_services.html`; add `partials/section_departments.html`, `partials/department_card.html`, `partials/dp_icon.html` (icon `{% if %}` chain). `index.html` swaps the include; `id="services"` stays.
- `static/css/departments.css` (prefix `dp-`; variables on `.dp-section`; card with gradient top bar and icon tile; arrows overlapping edges; View all pill; grid mode; RTL by logical properties; no `prefers-reduced-motion` override, per site decision). `base.html` links it only when `departments_section` exists.
- JS: extract the generic slider from `static/js/packages.js` into `static/js/slider.js` (glide, leading-card tracking, arrows, keyboard, View all, optional autoplay via `data-autoplay`, resize, live region), configured from data attributes and ids found inside the slider root (`[data-slider]`, `.js-track`, `.js-prev`, `.js-next`, `.js-viewall`, `.js-status`). `packages.js` keeps only the modal code. Both sections use `slider.js`. Risk control: do this as its own step, then run the packages tests and the headless Chrome checks of the packages slider (arrows glide, autoplay, View all, RTL) before touching departments.
- `base.html` loads `slider.js` (deferred) when either section exists, then `packages.js` when packages exist.

### B5. Admin (`admin_doctors.py` `DepartmentAdmin`, extended in place)

Keep `prepopulated_fields`, `search_fields`, delete = superuser only. Add `list_display` (name, icon, accent, show_in_services, is_active, sort_order, has details), `list_editable` (`show_in_services`, `is_active`, `sort_order`), fieldsets: **Names and slug**, **Card** (main descriptions EN/AR), **Look** (icon, accent), **Contact** (whatsapp_number), **Department page, coming later** (sub descriptions, image, alt texts, with preview and "Not shown on the website yet" help text), **Visibility** (show_in_services, is_active, sort_order). Image preview via a readonly field.

### B6. Seed (`0016_seed_departments`, data)

Idempotent (`get_or_create` by slug). Existing departments keep their data; set `show_in_services=True`, icon, accent and drafted EN/AR main descriptions on: General Medicine, Internal Medicine, Family Medicine, Dental Health, Obstetrics & Gynecology, Orthopedic, General Surgery. Add new departments (no doctors, so no chip): Urgent care & observation, Pharmacy & opticals, Laboratory & checkups, Pediatrics, Dermatology, using the reference texts for the first three. Order: `sort_order` is shared with the Doctors filter chips, so the three reference departments get 1-3 and the existing ones are renumbered after them; the chips for existing departments keep their relative order. Arabic texts are drafts flagged "needs native review". Sub descriptions, images and WhatsApp numbers blank. No "TODO" or place text in seed copy.

### B7. Tests (`tests.py`)

- Builder: order, `show_in_services` filter (doctors-only departments excluded), Arabic fallback and required rules (clean), accent by position and explicit, icon default, `url` per language and the `DEPARTMENT_PAGES_ENABLED` switch (patched constant, cache cleared), `sub_paragraphs` splitting and language fallback, whatsapp own vs default (not in markup), `None` when empty / `DatabaseError`.
- Model: slug uniqueness with collision (two names with the same slug), image validator (type, size, min width), alt-text rule, variants created and removed on replace/clear/delete (temp `MEDIA_ROOT`, pattern of `PK_MEDIA`).
- Markup: all cards in HTML, `h3` per card, "More details" link, no sub description or image or WhatsApp number in the home page HTML, no `site.services`, section id `services`.
- Cache: invalidation via `Department` and `InfoSlot` saves; the Doctors tests still pass (chips unchanged).
- Admin: add/edit with fieldsets, `list_editable` works, validation messages.
- Location test from part A.

### B8. Docs

Update `.claude/docs/design/09-departments-section.md` (this file) with "as built" notes, and mention the new section in any index that lists sections.

## Order of work

1. A: location fix + tests + grep check; commit "Fix clinic location to Riyadh".
2. B1 model + migration + model tests.
3. B2/B3 builder + strings + builder tests.
4. B4 step 1: extract `slider.js` from `packages.js`; re-verify packages (tests + browser).
5. B4 step 2-3: templates, CSS, wiring; delete old section.
6. B5 admin; B6 seed; B7 remaining tests.
7. Verification, then commit "Add Departments section". Do not push without being asked.

## Verification

- `py manage.py check`, `py manage.py makemigrations --check`, `py manage.py test landingpage` (all existing 140 tests plus new).
- Headless Chrome (puppeteer-core in the scratchpad) EN and AR at 1400, 800 and 375 px: card look vs `Capture.PNG`, arrows glide one card, status text, View all grid and Show less, no horizontal overflow, no console errors, packages slider still behaves (regression).
- Rendered HTML check: no sub description, image or number on cards; `More details` links `/departments/<slug>/` and `/ar/departments/<slug>/`.
- Grep `Makkah|مكة` shows only the clinic name; JSON-LD locality is Riyadh.

## Risks and open points

- The existing `Department` is shared with Doctors: any change to `slug`/`is_active` semantics breaks chips, hence the separate `show_in_services` flag and unchanged slug behaviour.
- `slider.js` extraction touches the shipped packages section: covered by the regression step above; if it proves risky, fall back to a copied `departments.js` (spec Q2).
- Riyadh coordinates are a placeholder until the exact address or map link is supplied.
- The details page does not exist: the "More details" link returns 404 until it is built (switchable by `DEPARTMENT_PAGES_ENABLED`).
- Seeded Arabic text is a draft and needs native review; seeded English descriptions for the five non-reference departments are drafts too.

## As built (notes)

- Part A committed as `d1b5db7` (Riyadh location). Existing database rows (home-page SEO text `PageSeo`, carousel slide alt texts) still say Makkah: they are data, edit them in the admin (Page SEO and Slides).
- `static/js/slider.js` is now the shared slider (markup hooks: `data-slider` on the section, `data-mode`, `data-track`, `data-card`, `data-prev`, `data-next`, `data-viewall`, `data-viewall-label`, `data-status`; autoplay only with `data-autoplay="1"`, paused through `slider:hold` / `slider:release` events). `packages.js` keeps only the flyer modal. Packages checked again in headless Chrome (arrows, status text, View all, autoplay, modal) after the extraction.
- Departments: model fields on the existing `Department` (migration `0015`), seed `0016` (12 cards, 3 doctors-only departments hidden), builder `departments.py`, templates `section_departments.html`, `department_card.html`, `dp_icon.html`, `static/css/departments.css`, admin fieldsets in `admin_doctors.py`.
- The subtitle holds the clinic name and Riyadh as plain text in `UI` (`dp_subtitle`), not placeholders.
- Seeded Arabic and the English texts of the non-reference departments are drafts: review them in the admin.
- The "More details" link (`/departments/<slug>/`) 404s until the page exists; `DEPARTMENT_PAGES_ENABLED = False` in `departments.py` hides it.
- Tests: 161 pass (21 new).

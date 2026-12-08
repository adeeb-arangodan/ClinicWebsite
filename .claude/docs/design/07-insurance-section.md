# Plan: "Insurance Information" section

Implements `.claude/docs/spec/insurance-section-spec.md` (section numbers below refer to it). Follows plans 02-06: database-driven content edited in Django admin, server-rendered `/` and `/ar/`, cached builder with signal invalidation, a `DatabaseError` never breaks the page, no `prefers-reduced-motion` rule (site-wide product decision).

## Context
`partials/section_insurance.html` is a static placeholder that loops over `SITE['insurers']` (`views.py` line ~52, `<h3>` per insurer, TODO copy). It is replaced by a dark teal band with a glass card: a continuously moving strip of provider tiles (logo + name, from the database), hard-coded text, and two buttons (Enquire on WhatsApp, Call). Only the providers and two contact numbers are editable; all text is hard-coded in `UI`.

## Decisions taken as defaults
- Spec section 0 stands: no `ClinicContact`; numbers come from `InsuranceSettings.whatsapp` / `.phone`, else the Info strip via `default_whatsapp()` and a new `default_phone()`.
- Position unchanged: after Services, before Packages. Navbar link `#insurance` already exists; no navbar change.
- Logos: PNG/JPEG/WebP only, max 200 KB, min 120x120 px. SVG not allowed.
- `imaging.make_variants` converts to RGB, which would turn transparent logos black or white-boxed. A new `make_logo_variants` in `imaging.py` keeps the alpha channel and writes `<stem>.webp` plus `<stem>.png` (square-fit into 120x120 on a transparent canvas, so the CSS box is always the same size). The doctors photo path is untouched.
- Marquee: pure CSS translate keyframe; a ~1 KB script only (a) decides static vs animated from measured widths, (b) wires the Pause/Play button, (c) pauses when the tab is hidden.
- Tile 96x150 px, gap 14 px, speed 35 px/s: `seconds_per_card = (96 + 14) / 35 = 3.14`, a constant `SECONDS_PER_CARD = 3.1` in `insurance.py` beside the CSS variable defaults (documented as derived).
- Arabic strings are drafts for native review. No visible placeholder providers are seeded.
- Build order is bottom-up so each step is testable alone: models, builder, template, CSS/JS, admin, cleanup.

## Steps

### 1. Image helper (`landingpage/imaging.py`)
- Add `make_logo_variants(src, dest_stem, size=120)`: open with Pillow, convert to RGBA, `thumbnail((size, size))`, paste centered on a transparent `size x size` canvas, save `.webp` (quality 85, lossless alpha preserved) and `.png` (optimize).
- Add `LOGO_FORMATS = ('webp', 'png')` and make `remove_variants`/`variants_exist` accept an optional extension tuple (default stays the photo `FORMATS`), so existing callers and tests do not change.

### 2. Models and migration `0010_insurance_schema` (`landingpage/models.py`)
- `InsuranceProvider` fields per spec 3.1. `logo = ImageField(upload_to='insurance/originals', blank=True)` (original kept under `MEDIA_ROOT/insurance/originals`); `help_text="Use only logos you are authorized to display."`.
- Validator `validate_insurance_logo`: extension and Pillow `format` in {PNG, JPEG, WEBP} (reject SVG and anything Pillow cannot open), size <= 200 KB, both sides >= 120 px.
- `clean()`: `name_ar` required when `is_active`.
- `save()`: after the file is stored, `make_logo_variants` into `MEDIA_ROOT/insurance/<slug>-<id>-120.<ext>`; remove old variants when the logo changes or is cleared; `delete()` removes variants. `logo_urls()` returns `{webp, png, width: 120, height: 120}` or `None` (same shape idea as `Doctor.photo_urls`). Slug is generated from `name_en` plus the id so names never collide.
- `InsuranceSettings(whatsapp, phone)`: both `CharField(30, blank=True, null=True)`, `pk=1` forced, `get_solo()` = `filter(pk=1).first() or cls(pk=1)` (same as `DoctorsSettings`). `clean_fields`/`clean()` run `normalize_whatsapp` (whatsapp) and `infostrip.tel_href` (phone) and store the normalised digits; invalid input raises a `ValidationError` naming the field.
- Cache key `INSURANCE_CACHE_KEYS = ('insurance_section:en', 'insurance_section:ar')` next to `DOCTORS_CACHE_KEYS`; signals (post_save/post_delete) on `InsuranceProvider` and `InsuranceSettings` delete both keys. The existing `InfoSlot` signal also deletes them (number fallbacks).
- Migration `0010` is generated (schema only) and `0011_seed_insurance_settings` creates the `InsuranceSettings` row (numbers blank) and no providers. Reverse is a no-op.

### 3. Builder (`landingpage/insurance.py`, new)
- `default_phone()` added to `serviceenquiry.py` beside `default_whatsapp()`, sharing a small `_slot_numbers(keys)` helper so the slot-parsing logic exists once; `default_whatsapp()` is rewritten on top of it with identical behavior.
- `get_insurance_section(lang, ui)` returns a dict or `None`, cached per language for 3600 s under `insurance_section:<lang>`:
  - one query for active providers ordered by `(sort_order, id)`; the settings row and the two default-number reads are part of the same cold build.
  - provider dicts: `name` (EN or AR), `logo` (urls or `None`), `alt` (custom alt, else `"<name> insurance logo"` / `"شعار تأمين <name>"`).
  - `wa_href = build_wa_link(number, ui['insurance_wa_message'])` using `whatsapp or default_whatsapp()`; empty number -> `None` (button omitted). `tel_href` from `phone or default_phone()` via `tel_href()`; empty -> `None`.
  - marquee data: `count`, `animate = count >= 5` (JS may switch it off, see step 5), `copies = min(6, max(2, ceil(2 * 1240 / (count * 110))))`, `duration = round(count * SECONDS_PER_CARD, 1)`. With fewer than 5 providers `animate = False` and `copies = 1`.
  - `DatabaseError` is logged and returns `None`.
- `views.py`: import it; `index()` adds `insurance_section`; remove `SITE['insurers']`; add the `insurance_*` keys to `UI['en']` and `UI['ar']` (spec 3.2 table, including `insurance_wa_message`, `insurance_pause`, `insurance_play`). `grep` for other readers of `site.insurers` first; the FAQ placeholder text stays.

### 4. Template (`templates/partials/section_insurance.html`, rewritten)
- Wrapped in `{% if insurance_section %}`; markup per spec section 5: `<section id="insurance" class="insurance" lang dir aria-labelledby>`, decorative `.ins-plus`, `.container.ins-container` (needed so the site-wide slide-up in `site.js` still applies), `.ins-card` (+ `ins-card--solo` when there are no providers).
- Strip: `<div class="ins-strip" data-animate="1|0" style="--ins-count:N; --ins-copies:K; --ins-duration:Ts">` containing `<ul class="ins-track" aria-label>`; first loop renders real tiles, a second loop (`copies - 1` times, skipped when `animate` is false) renders duplicates with `aria-hidden="true"`, `inert`, `alt=""`. Tile: badge with `<picture>` (webp source + png `<img>`, `width="120" height="120"`, `loading="lazy"`) or the inline shield SVG, then `<span class="ins-name">`.
- Pause button (`hidden` in markup, unhidden by JS only when animating): `aria-pressed="false"`, label from `ui.insurance_pause`.
- `.ins-actions`: WhatsApp link (`target="_blank" rel="noopener noreferrer"`, arrow SVG) when `wa_href`, Call link (`href="tel:+..."`, phone SVG) when `tel_href`; omitted block if neither.
- `base.html`: link `css/insurance.css` and `js/insurance.js` when `insurance_section` is set (same pattern as doctors).

### 5. CSS and JS (`static/css/insurance.css`, `static/js/insurance.js`, new)
- CSS: all design values as variables on `.insurance` (spec section 2); band gradient, glass card, 3-column grid at >= 992 px and 1 column below (strip, text, actions); tile and badge sizes change only through variables at the 575/991 breakpoints; strip height reserved by CSS (`--ins-tile-h` + padding) so there is no layout shift.
- Marquee: `.ins-track { display:flex; gap; width:max-content; animation: ins-scroll var(--ins-duration) linear infinite; }`, keyframe translates by `calc(-1 * var(--ins-count) * (var(--ins-tile-w) + var(--ins-tile-gap)))`; `[dir="rtl"]` uses `animation-direction: reverse` (the track is inline-start anchored, so the same keyframe works mirrored). `animation-play-state: paused` on `.ins-strip:hover`, `:focus-within`, `.is-paused`, `.is-hidden`.
- Static mode: `[data-animate="0"]` -> no animation, `justify-content:center`, `.ins-dup` hidden. Edge fade via `mask-image` on `.ins-strip[data-animate="1"]`.
- Hover/lift: tile `translateY(-3px)` + stronger shadow; WhatsApp button lifts 2 px and the arrow nudges (mirrored in RTL); Call button fills white on hover. All 180 ms, no reduced-motion rule.
- Arabic: drop uppercase and letter-spacing on the eyebrow. Focus rings `3px solid #8ff0d2` on both buttons and the Pause button; buttons min height 52 px, Pause 48x48.
- JS (about 1 KB, defer): on load/resize compare `track.scrollWidth / copies` (one set) to the strip width; if the set fits, set `data-animate="0"` and hide the button, else keep animating and unhide the Pause button; Pause toggles `.is-paused` and `aria-pressed`/`aria-label`; `visibilitychange` toggles `.is-hidden`. Without JS the server's `count >= 5` decision applies.

### 6. Admin (`landingpage/admin_insurance.py`, new, imported at the end of `admin.py`)
- `InsuranceProviderAdmin`: `list_display` (logo thumbnail from `logo_urls`, name_en, name_ar, is_active, sort_order), `list_editable` (is_active, sort_order), `search_fields`, `ordering`, fieldsets with EN and AR side by side, readonly image preview on the form, help text for the logo rules; bulk delete kept (cards are low-risk), warning through `messages.warning` when more than 24 providers are active (shown on save and on the changelist).
- `InsuranceSettingsAdmin`: only `whatsapp` and `phone` with help text ("Leave blank to use the Info strip number"), no add if the row exists, no delete.
- Staff group gets add/change/delete on providers and change on settings via the existing group-setup mechanism (check how the doctors admin does it; there is no group command yet, so this is documented in the plan's notes rather than coded).

### 7. Tests (`landingpage/tests.py`, new `InsuranceSectionTests`, `InsuranceModelTests`, `InsuranceAdminTests`)
- Builder: no providers -> solo layout, no strip; 4 providers -> static (`animate` false, no duplicates); 5+ -> animate, duplicates `aria-hidden` with empty alt, duration scales with count (2x providers -> 2x duration), `copies` formula; Arabic names/alt; hidden providers absent.
- Numbers: override whatsapp/phone used; blank falls back to Info strip slots; none anywhere -> buttons omitted; WhatsApp link goes through `build_wa_link` with the active-language message (EN and AR).
- Cache: warm render uses 0 queries, cold uses 1 provider query plus the shared reads; saving a provider, the settings row or an `InfoSlot` clears both languages; `DatabaseError` omits the section and the page still returns 200.
- Model: SVG, oversized (> 200 KB), tiny and non-image uploads rejected; `name_ar` required for active providers; variants created and removed on change/delete; number normalisation and invalid number errors.
- Admin: changelist/add/change pages load; `list_editable` works; the >24 warning appears; settings admin refuses a second row.
- Existing suites still pass; `ServiceEnquiryTests.hrefs()` is already scoped to its section so the new `wa.me` link does not affect it.

### 8. Verification (headless Chrome, scratchpad scripts; fresh `--noreload` server)
- Screenshots `/` and `/ar/` at 1400, 800, 375 px with 6 providers (temporary dev rows with and without logos); no horizontal scroll; CLS 0.
- Marquee: sample the track's transform over time (constant px/s, equal speed with 6 vs 12 providers), no jump at the loop point, pause on hover and focus, Pause button by keyboard (`aria-pressed`), RTL reverses; 3 providers -> static and centered.
- `/ar/` fully mirrored (strip on the right, arrow mirrored). Run `py manage.py test landingpage`.
- Remove the temporary providers afterwards; do not commit or push unless asked.

## Files
New: `landingpage/insurance.py`, `landingpage/admin_insurance.py`, `landingpage/static/css/insurance.css`, `landingpage/static/js/insurance.js`, migrations `0010_insurance_schema.py` and `0011_seed_insurance_settings.py`.
Changed: `landingpage/models.py`, `landingpage/imaging.py`, `landingpage/serviceenquiry.py`, `landingpage/views.py`, `landingpage/admin.py`, `landingpage/templates/base.html`, `landingpage/templates/partials/section_insurance.html`, `landingpage/tests.py`.

## Open items carried from the spec
Real provider names and logos, logo authorisation, honouring reduced motion for the marquee, final WhatsApp message and "Enquire on WhatsApp" label, Arabic wording review. None blocks the build.

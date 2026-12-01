# Plan: Info Strip Slider

Implements `.claude/docs/spec/info-strip-slider-spec.md`. Follows the pattern of plans 02 and 03 (database-driven content in Django admin, server-rendered, `/` and `/ar/`).

## Context
A dark strip under the hero carousel shows five fixed slots (packages, hours, location, phone, email), each with a heading fixed in code and one value. Values come from the database (`InfoSlot`), phone numbers and the email become `tel:` / `mailto:` links automatically, Arabic pages show Arabic-Indic digits, and the strip slides automatically with a Pause button. Open questions in the spec (location text, email, hours wording, reduced motion, cache backend, items per view) are handled with the defaults named below and are easy to change afterwards.

## Decisions taken as defaults (change later if answered differently)
- Reduced motion: follow the site decision (always on), with a visible Pause/Play button.
- Cache: Django's default local-memory cache; the code uses `django.core.cache`, so Redis or file cache later needs only a settings change.
- Visible slots: 3 at >= 992px, 2 at >= 576px, 1 below; step one slot every 5 s; loops back to the start.
- Hours and location text are entered by hand in the slot (not generated from `SITE['hours']`).
- Phone numbers are shown as typed; seed value `+966 56 633 1262`. Email seed `info@example.com` (placeholder until confirmed).
- Without JavaScript the strip is a horizontally scrollable snap row (all slots still in the HTML). This differs from the spec's "wrapping row" wording on purpose: wrapping would change the strip's height when JS loads and cause layout shift. Update spec section 3 to match.

## Steps

### 1. Model and migration (`landingpage/models.py`)
- `InfoSlot`: `key` (unique, choices `packages|hours|location|phone|email`), `is_enabled` (default True), `order`, `value`, `value_ar` (blank), `link_href` (blank, optional).
- `clean()`: `value` required for `hours`, `location`, `phone`, `email`; `link_href` allowed only for `location` and must start with `https://`; `email` value must contain `@`.
- `post_save` / `post_delete` signal: delete cache keys `info_strip:en` and `info_strip:ar`.
- `makemigrations` creates `0002_infoslot`.

### 2. Strip builder (`landingpage/infostrip.py`, new)
- `get_info_slots(lang)`: `cache.get('info_strip:<lang>')`; on a miss run one query (`InfoSlot.objects.filter(is_enabled=True).order_by('order')`), build slot dicts, `cache.set(..., 3600)`.
- Slot dict: `key`, `heading` (from the `UI` dict by language), `icon` name, and either `text` (hours, location, optional `href` for location) or `parts` (phone: list of `{text, href}` joined by " · "; email: one part; packages: fixed label and `#packages`).
- Phone parsing: split the value on `·`, `|`, `,` or `/`; for each part keep digits and a leading `+`; `+966...` used as is, leading `0` replaced by `+966`, anything unparseable is plain text without a link (R2). Email value becomes `mailto:`.
- Arabic: use `value_ar` if filled, else `value`; apply `arabic_digits` to displayed text (never to hrefs and never to the email).
- Error handling (R3): wrap the query in `try/except DatabaseError`, log with `logger.exception`, return `[]` and do not cache the failure. An empty list means the partial renders nothing.

### 3. Template filter (`landingpage/templatetags/__init__.py`, `landing_extras.py`, new)
`arabic_digits` maps `0123456789` to `٠١٢٣٤٥٦٧٨٩`. Used by the builder (Python call) so the template stays simple.

### 4. UI strings and view (`landingpage/views.py`)
- Add to `UI['en']` and `UI['ar']`: strip region label, headings (`Offer Packages`, `Opening hours`, `Location`, `Call our clinic`, `Email`), packages link label `View packages →` (Arabic draft: `تصفح الباقات ←`), `pause`, `play`. Arabic wording needs native review (spec Q4).
- `index()` adds `info_slots = get_info_slots(lang)` to the context.

### 5. Template (`templates/partials/info_strip.html`, new; included in `index.html` right after the carousel include)
- `{% if info_slots %}` wrapper; `<section class="info-strip" aria-label="{{ ui.strip_label }}">` with a `<ul class="info-strip-track">` and a Pause/Play `<button>`.
- One `<li class="info-slot">` per slot: icon tile (inline SVG, `aria-hidden`), heading, value line. Phone and email values wrapped in `<bdi dir="ltr">`; links use the existing underline style; Arabic page mirrors via logical CSS properties.

### 6. CSS (`static/css/site.css`)
- Strip: dark navy background, fixed `min-height` (about 86px), 1px dividers (`border-inline-start`), icon tile 44px with teal outline, heading in `#7fe3ee`-like teal (check contrast >= 4.5:1), value in light grey, links underlined, focus ring visible on light-on-dark.
- Track: `display: flex; overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none`; slot width `33.333%` / `50%` / `100%` per breakpoint, `flex: 0 0 <width>`; links and the button have 48px touch height.
- Logical properties only, so `/ar/` needs no extra rules.

### 7. JavaScript (Swiper)
- Swiper 11 from the CDN (`swiper-bundle.min.css/js`), included in `base.html` only when `info_slots` is non-empty. Markup uses `.swiper > .swiper-wrapper > .swiper-slide.info-slot`.
- About 35 readable lines in `site.js`: one `new Swiper(el, {...})` with `loop` (when more than 3 slots), `speed: 600`, `slidesPerView` 1 / 2 / 3 by breakpoint, `autoplay: {delay: 5000, pauseOnMouseEnter: true, disableOnInteraction: false}`, `keyboard`, `a11y`. Plus the Pause/Play button (hidden while `swiper.isLocked`) and stop/start of autoplay on `focusin` / `focusout`.
- One direction: the loop clones slots, so after the last slot it keeps moving forward; there is no reverse slide. Swiper uses CSS transitions, so the animation ignores OS reduced motion (site-wide decision). It never scrolls the page and handles right-to-left itself.

### 8. Admin (`landingpage/admin.py`)
`InfoSlotAdmin`: `list_display` (key, value, order, is_enabled), `list_editable` (order, is_enabled), `key` read-only after creation, `has_add_permission` false once all five keys exist (editors cannot create new slot types), help text explaining that phone numbers and the email are typed as plain text.

### 9. Seed (`management/commands/seed_info_strip.py`, new)
Idempotent: creates the five slots in order packages, hours, location, phone, email if missing. Values: hours `6 AM – 11 PM, every day` (draft), location `TODO: correct location (spec Q2)`, phone `+966 56 633 1262`, email placeholder. Never overwrites existing rows. Also change `SITE['phone']` / `phone_href` in `views.py` to the same number so the footer and JSON-LD match.

### 10. Tests (`landingpage/tests.py`)
- All enabled slots in the HTML in order; disabled slot absent; no slots means page 200 with no strip.
- Phone parsing: `+966 56 633 1262` gives `tel:+966566331262`; `056 633 1262` gives the same; two numbers give two links; garbage gives plain text, no link.
- `/ar/`: digits Arabic-Indic in text, ASCII in hrefs, email unchanged, `dir="ltr"` on numbers.
- Query count: cache cleared then `assertNumQueries(1)` around `get_info_slots`; warm call `assertNumQueries(0)`; saving a slot invalidates the cache.
- DB error: patch the queryset to raise `DatabaseError`; page still 200, error logged.
- Validation: `link_href` rejected for non-location or non-https; email without `@` rejected.

### 11. Docs
Update spec section 3 (no-JS fallback wording) and mark decided items in section 9 after the user confirms them.

## Critical files
`landingpage/models.py`, `landingpage/infostrip.py` (new), `landingpage/templatetags/landing_extras.py` (new), `landingpage/views.py`, `landingpage/admin.py`, `landingpage/templates/partials/info_strip.html` (new), `landingpage/templates/index.html`, `landingpage/static/css/site.css`, `landingpage/static/js/site.js`, `landingpage/management/commands/seed_info_strip.py` (new), `landingpage/tests.py`, migration `0002_infoslot`.

## Reuses
`UI` dict and `get_page_seo` pattern in `views.py`, the seed-command style of `seed_carousel`, admin patterns in `landingpage/admin.py`, the always-on animation rules in `site.css`.

## Verification
1. `py manage.py makemigrations`, `migrate`, `seed_info_strip`, `check`, `test`.
2. Test client: `/` and `/ar/` return 200; strip HTML contains five slots; Arabic page has Arabic-Indic digits; hrefs are `tel:+966566331262` and `mailto:`.
3. Admin: edit a phone number and the strip updates on reload; disable a slot and it disappears; delete all slots and the page still renders.
4. Headless Chrome screenshots at 1400px, ~800px and a narrow width for `/` and `/ar/`: layout, dividers, RTL mirroring, no height change between initial paint and after JS runs (CLS check via `PerformanceObserver` `layout-shift` entries).
5. Run Lighthouse (accessibility >= 95, CLS 0) on both pages if available (`npx lighthouse`); otherwise a manual keyboard and screen-reader pass: Tab reaches each link and the Pause button, Arrow keys move slots, auto-advance pauses on focus.
6. Real phone or device-mode check that the `tel:` and `mailto:` links open the dialer and mail app.

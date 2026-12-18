# Patient reviews section (Google reviews): implementation plan

Status: plan, nothing implemented. Spec: `.claude/docs/spec/reviews-section-spec.md` (read it first). One piece of work, one commit.

## 0. Findings that shape the design

1. The current section is `partials/section_testimonials.html` (English TODO testimonials from `SITE['testimonials']` in `views.py`, lines 48 to 52). `index.html` includes it (line 73). Nothing else reads `SITE['testimonials']` (grep confirmed), so both can be removed. The new section keeps `id="testimonials"`.
2. Reuse, do not rewrite:
   - Singleton pattern: `DoctorsSettings` (`pk=1` forced in `save()`, `get_solo()`) and its admin (`has_add_permission` only when no row, no delete).
   - Cache pattern of `departments.py` / `gallery.py` (`_raw(lang)` cached 3600 s, receivers clear `reviews_raw:<lang>`).
   - Shared slider `static/js/slider.js` (hooks `data-slider`, `data-mode`, `data-position`, `data-track`, `data-card`, `data-prev`, `data-next`, `data-viewall`, `data-viewall-label`, `data-status`); static grid below four items exactly as the Gallery does (no `data-slider` attributes at all).
   - Date and digit helpers: `ARABIC_DIGITS` (`infostrip.py`), `EN_MONTHS` / `AR_MONTHS` and `_date` / `_digits` in `packages.py`; `riyadh_today()` for the "not in the future" rule. Import them; do not copy the month lists. If importing from `packages.py` feels wrong, move the three tiny helpers to a new `landingpage/formats.py` and re-import them in `packages.py` (only if the move is small and the Packages tests stay green).
   - Admin registration by an import at the end of `admin.py` (like `admin_gallery`).
3. Heading rules (eyebrow, H2, subtitle) are copied into `reviews.css` with an `rv-` prefix, as decided for the Gallery, so the shipped `departments.css` and `gallery.css` are not touched.
4. **No JSON-LD rating markup** (spec section 0). The JSON-LD builder in `views.py` is not changed; a test guards that `aggregateRating` and `"Review"` never appear.
5. The section is optional: the builder returns `None` without active reviews, so neither the section nor its CSS link is rendered. Only the empty summary row is seeded, never reviews.

## A. Models (`models.py`, migration `00NN_reviews_schema`, generated)

Constants: `REVIEWS_CACHE_KEYS = [f'reviews_raw:{lang}' for lang in ('en', 'ar')]`, `REVIEW_TEXT_MAX = 800`, `GOOGLE_HOSTS` (tuple of allowed host suffixes: `google.com`, `google.com.sa`, `g.page`, `goo.gl`, `maps.app.goo.gl`, `search.google.com`), `validate_google_url(value)` (https only; host equals or ends with `.` + an allowed suffix; clear message).

**`GoogleReview`**: `author_name` (80), `rating` (PositiveSmallIntegerField, choices 1 to 5, validators min 1 max 5), `review_date` (DateField), `text` (TextField, max 800 via validator), `source_url` (URLField, blank, validated with `validate_google_url`; stored, not shown), `sort_order`, `is_active`, `created_at`, `updated_at`. `Meta.ordering = ('sort_order', '-review_date', '-id')`. `clean()`: strip name and text (blank not allowed), `review_date` not after `riyadh_today()`.

**`ReviewsSummary`** (single row): `rating` (DecimalField 2,1, null/blank, 0.0 to 5.0), `review_count` (PositiveIntegerField, null/blank), `google_reviews_url` (URLField 500, blank, `validate_google_url`), `write_review_url` (same), `updated_at` (`auto_now`). `verbose_name = 'reviews summary'`; `get_solo()`; `save()` forces `pk=1`; `clean()`: rating and count must both be set or both blank (message names the missing one).

Receivers: one `post_save`/`post_delete` receiver on both models clears `REVIEWS_CACHE_KEYS`.

**Data migration `00NN+1_seed_reviews_summary`**: idempotent `get_or_create(pk=1)` with blank values. No reviews seeded.

## B. Builder `landingpage/reviews.py` (new)

- Helpers (pure functions, unit-tested):
  - `format_count(n, lang)`: below 1000 the exact number (Arabic digits in `ar`); from 1000 `round(n / 1000, 1)` formatted with one decimal and a trailing `.0` dropped, then `k` (English) or ` ألف` (Arabic, decimal separator `٫`). Round half up with `Decimal`, not float rounding, so 1950 gives `2k` and 12340 gives `12.3k`; guard against `999950` rounding to `1000k` (fall back to `1M`-style is out of scope; cap the display at `999.9k`, a count above that is unrealistic here).
  - `format_rating(value, lang)`: one decimal ("3.9"; Arabic digits and `٫`).
  - `star_fill_percent(value)`: `value / 5 * 100`, so 3.9 gives 78 (kept as a number for an inline `--rv-fill` style).
  - `review_date(value, lang)`: reuse `_date`.
- `_raw(lang)` (cached): active reviews in model order, each as `{id, name, rating, rating_label (ui['rv_stars_label'].format(n)), date (formatted), text}`; `source_url` is not included.
- `get_reviews_section(lang, ui)`: returns `{eyebrow, heading, reviews, count, slider (count >= 4), position_template, summary, links}` or `None` (no active reviews, or `DatabaseError`, logged). `summary` is `{rating_text, count_text, count_exact, fill_percent, text}` only when both numbers are set; `text` fills `rv_summary` / `rv_summary_one`. `links` is `{google, write}` with `None` when blank. The summary row is read inside the same cached structure (it has no per-request data), so saving it also clears the cache (receiver).

## C. Strings and view

`rv_*` keys in `UI['en']` and `UI['ar']` in `views.py` exactly as in the spec section 2. Add `'reviews_section': get_reviews_section(lang, UI[lang])` to the context. Remove `SITE['testimonials']`.

## D. Templates and static

- Delete `partials/section_testimonials.html`; `index.html` includes `partials/section_reviews.html` at the same place.
- `section_reviews.html`: `<section id="testimonials" class="rv-section" aria-labelledby="testimonials-title" lang dir [data-slider]>`; eyebrow, H2, optional summary line (`rv_stars` partial with `--rv-fill`, bold rating, text), then either the static `ul.rv-grid.rv-n{count}` or the slider markup identical in structure to the Gallery's; then the button row: `<a class="rv-google" href target="_blank" rel="noopener noreferrer">` with the external-link SVG and a visually hidden `rv_new_tab`, plus the optional "Write a review" link.
- `review_card.html`: `<li class="rv-card" data-card><article>`: stars (`role="img"`, `aria-label`), `<p class="rv-text" dir="auto">{{ r.text|linebreaksbr }}</p>` (auto-escaped first, `linebreaksbr` only adds `<br>`), `<p class="rv-by"><strong dir="auto">{{ r.name }}</strong> <span aria-hidden="true">·</span> <time>{{ r.date }}</time></p>`. Use `<time datetime="YYYY-MM-DD">` (add `iso` to the row data).
- `rv_stars.html` (included for the card and the summary): five SVG star paths in a grey layer plus a gold layer clipped by `width: var(--rv-fill)`; card stars use fill 20 per star (`rating * 20 %`) so a whole-number rating fills exactly.
- `static/css/reviews.css`: variables on `.rv-section` (spec section 5); heading rules copied from `gallery.css`; flat outline card (radius 26px, 1px border); 4-line clamp in the row, full text in grid mode; grid 1/2/3 columns at 576/768/1200; slider, arrows and View all styles mirrored from `gallery.css` with `rv-` names; outline pill `rv-google` (min height 48px, radius 999px); RTL by logical properties (`--rv-flip` for the arrows and the external-link icon); no `prefers-reduced-motion` override (site decision).
- `base.html`: link `css/reviews.css` when `reviews_section`; add `or reviews_section.slider` to the `slider.js` condition.

## E. Admin `landingpage/admin_reviews.py` (new, imported at the end of `admin.py`)

- `GoogleReviewAdmin`: list display `stars` (text "★★★★☆"), `author_name`, `review_date`, `excerpt` (60 chars), `is_active`, `sort_order`; `list_editable` `is_active`, `sort_order`; filters rating and `is_active`; search author and text; fieldsets Review (author, rating, date, text with the "paste exactly" help text) and Visibility (`is_active`, `sort_order`, `source_url`); textarea rows 6; delete superuser only.
- `ReviewsSummaryAdmin`: no add when a row exists, no delete; fieldsets Overall rating (rating, review count, a readonly `example` that renders the summary text for English using the same helpers) and Links; readonly `updated_at`; `changeform` and `changelist` show a `messages.warning` when `updated_at` is older than 90 days and a rating is set (same idea as `_warn_if_many` in `admin_insurance.py`).

## F. Tests (`tests.py`, no media needed)

- `ReviewsModelTests`: rating range, future date, blank name/text, text length, summary singleton and `get_solo`, rating/count pairing, URL validation (https, allowed hosts, rejected look-alike host such as `google.com.evil.example` and `evilgoogle.com`).
- `ReviewsFormatTests`: `format_count` (742, 1000, 1800, 1950, 2000, 12340; Arabic), `format_rating`, `star_fill_percent(3.9) == 78`, `review_date` EN and AR.
- `ReviewsSectionTests`: `None` when empty or `DatabaseError`; inactive hidden; order; summary hidden when incomplete; links hidden when blank; singular count text; cache cleared by saves of either model; page markup (heading per language, `id="testimonials"` once, escaped review text, `<br>` from newlines, Google link `target="_blank"` and `rel="noopener noreferrer"`, old testimonials and "TODO" gone, no `aggregateRating`/`"Review"` in the page); static for three, slider markup for four.
- `ReviewsAdminTests`: pages load, add a review, summary add only once and no delete, non-superuser cannot delete a review, stale-summary warning.
- Existing 176 tests must still pass.

## Order of work

1. Models, migrations (schema + summary row), model tests.
2. Builder helpers + `UI` strings + view wiring, helper/builder tests.
3. Templates, CSS, `base.html`; remove the old section and `SITE['testimonials']`.
4. Admin and admin tests.
5. Verification below; one commit "Add Google reviews section replacing testimonials". Do not push unless asked.

## Verification

- `py manage.py check`, `py manage.py makemigrations --check`, `py manage.py test landingpage`.
- Headless Chrome (puppeteer-core in the scratchpad) with temporary reviews and a summary created through the shell and removed afterwards: EN and AR at 1400, 800 and 375 px; 3 reviews (static) and 5 (slider, arrows, View all, Show less); proportions against `Capture.PNG`, the summary line with 3.9 partial stars, RTL mirroring, no horizontal overflow, no console errors; an English review on the Arabic page reads left to right (`dir="auto"`).
- Restart the dev server after shell-created rows (its cache is per process).
- Grep: no leftover `section_testimonials`, `site.testimonials`, `TODO Patient`.
- Regression: Departments, Packages and Gallery sliders unaffected.

## Risks and open points

- The overall numbers are typed by hand and can go stale (spec Q4); the admin warning is the only guard.
- Review text may contain any language and characters: escaping and `dir="auto"` are tested; very long unbroken strings need `overflow-wrap: anywhere` on `.rv-text`.
- Google host validation can reject a legitimate short link format; the error message says which hosts are allowed, and the list is one constant to extend.
- Removing `SITE['testimonials']` leaves no fallback copy: the section simply does not appear until a review is pasted.
- Arabic strings are drafts needing native review.
- No rating structured data by design; if the owner later wants review rich results, that needs genuine third-party reviews and a policy check first.

## As built (notes)

- Models `GoogleReview` and `ReviewsSummary` (migration `0019`), summary row seed (`0020`), builder `landingpage/reviews.py` (cached per language, reviews and summary together), templates `section_reviews.html`, `review_card.html`, `rv_stars.html`, `static/css/reviews.css`, admin `admin_reviews.py`. The old testimonials section and `SITE['testimonials']` are removed; the section keeps `id="testimonials"`.
- The date helpers `_date` and `_digits` are imported from `packages.py` (no `formats.py` move was needed). The "not in the future" rule uses its own small Riyadh-date helper in `models.py` (importing `packages.py` there would be circular).
- The summary line is built from `rv_summary` with the rating split out (`summary.rest`) so the rating can be bold; stars fill by a CSS width (3.9 gives 78 %, measured 92 of 118 px in the browser).
- Hidden until the first active review exists. Three reviews or fewer: static grid; four or more: shared slider with View all (checked: status "Showing reviews 2 to 4 of 5", Arabic digits in Arabic).
- Checked in headless Chrome (EN/AR at 1400, 800, 375) with sample reviews: no horizontal overflow, no console errors, RTL mirrored, Google link opens in a new tab with `rel="noopener noreferrer"`.
- Tests: 192 pass (16 new). No rating structured data was added, by design.

# Patient reviews section (Google reviews): spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (Desktop). White section, eyebrow "PATIENT REVIEWS", very large navy H2 "What patients say", a row of three rounded outline cards (gold stars, review text, "name · date"), then a centred outline pill button "Read our Google reviews ↗". The reference shows placeholder text in square brackets; real reviews are pasted from Google by staff in the admin.

**Replaces the current "What Our Patients Say" section** (`partials/section_testimonials.html`, three English TODO testimonials in `SITE['testimonials']`). New in addition to the reference: an **overall rating line** such as "3.9 out of 5 · 1.8k Google reviews".

## 0. Decisions and corrections

| Item | Decision |
|---|---|
| Replaces testimonials | Remove `section_testimonials.html` and `SITE['testimonials']`; the new `partials/section_reviews.html` keeps the id `#testimonials` (same place in `index.html`, between Gallery and FAQ). |
| Data lives in the database | Two models: **`GoogleReview`** (one pasted review) and **`ReviewsSummary`** (the overall rating, review count and the Google links; a single row, like `DoctorsSettings` / `InsuranceSettings`). |
| Manual, not live | Nothing is fetched from Google (no Places API, no scraping). Staff copy reviews and the overall numbers by hand. Consequence: the overall numbers can go stale, so the admin shows when the summary was last edited (Q4). |
| **No review markup in structured data** | Do **not** add `aggregateRating` or `Review` to the JSON-LD. Google does not show rich results for ratings that a business writes about itself on its own site, and misusing the markup risks a manual action. This matches the existing code comment ("Do not add rating markup without real data"). The visible text is enough. |
| Language | `UI['en'|'ar']` dictionaries for the headings and labels, like the other sections. Review texts are shown **as written by the patient** (one text field, no translation); the same reviews appear on `/` and `/ar/`. |
| Honesty | Reviews are pasted word for word, including the star rating and date Google shows. Do not edit, merge, invent or hand-pick only 5-star reviews while showing the real overall score (the overall rating is shown exactly as Google shows it). The admin help text says so. |
| Branding | Text only ("Google reviews"). No Google logo or "G" mark in the first version (brand rules apply to the logo); Q5. |
| Location | Riyadh; "Safa Makkah" is only the clinic name. |

## 1. Placement and wiring

- App `landingpage`. Models in `models.py`; admin `admin_reviews.py` imported at the end of `admin.py`; builder `landingpage/reviews.py` with `get_reviews_section(lang, ui)`; migrations `00NN_reviews_schema` (generated) and `00NN+1_seed_reviews_summary` (data: creates the empty summary row).
- Templates: `partials/section_reviews.html`, `partials/review_card.html`, `partials/rv_stars.html` (inline SVG stars). Static: `static/css/reviews.css` (prefix `rv-`), linked from `base.html` only when the section exists. Slider: shared `static/js/slider.js` (see 5).
- Keep a `.container` child so the site-wide slide-up (`site.js`) still applies.
- Cache `reviews_raw:<lang>` (3600 s), cleared by a save/delete receiver on both models, like Departments and Gallery.

## 2. Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) | Used in |
|---|---|---|---|
| rv_eyebrow | Patient reviews | آراء المرضى | section |
| rv_heading | What patients say | ماذا يقول مرضانا | section (H2) |
| rv_summary | {rating} out of 5 · {count} Google reviews | {rating} من 5 · {count} تقييم على Google | summary line |
| rv_summary_one | {rating} out of 5 · 1 Google review | {rating} من 5 · تقييم واحد على Google | when the count is 1 |
| rv_stars_label | Rated {n} out of 5 | التقييم {n} من 5 | stars `aria-label` |
| rv_read_google | Read our Google reviews | اقرأ تقييماتنا على Google | button |
| rv_write | Write a review | اكتب تقييماً | optional second link |
| rv_view_all / rv_show_less | View all reviews / Show less | عرض كل التقييمات / عرض أقل | slider button |
| rv_slider_label | Patient reviews | آراء المرضى | list `aria-label` |
| rv_prev / rv_next | Previous reviews / Next reviews | التقييمات السابقة / التقييمات التالية | arrows |
| rv_position | Showing reviews {from} to {to} of {total} | عرض التقييمات {from} إلى {to} من {total} | live region |
| rv_new_tab | (opens in a new tab) | (يفتح في علامة تبويب جديدة) | visually hidden text on external links |

Review counts are formatted by one helper (see 3, ReviewsSummary). Arabic digits and month names reuse `ARABIC_DIGITS` and `AR_MONTHS` (as in `packages.py`).

## 3. Data model

### GoogleReview (one pasted review)

| Field | Type | Notes |
|---|---|---|
| author_name | CharField(80) | Required. The name as Google shows it (often "First L." or a nickname). |
| rating | PositiveSmallIntegerField 1 to 5 | Required (choices 1 to 5, validated). |
| review_date | DateField | Required. The date of the review. Shown as "12 Mar 2026" (Arabic: "١٢ مارس ٢٠٢٦"). Q2: Google itself shows "2 months ago"; staff enter the real date. |
| text | TextField (max 800) | Required. The review text exactly as written, in any language. Newlines kept as line breaks. |
| source_url | URLField, optional | Link to this one review on Google, if staff have it. Not shown in the first version (kept for later). |
| sort_order | PositiveIntegerField | Lower first. Default 0. |
| is_active | Boolean (default True) | Inactive reviews are hidden but kept. |
| created_at / updated_at | DateTime | Auto. |

Order on the page: `sort_order`, then newest `review_date`. Staff can therefore pin the best reviews by numbering them. Validation: rating 1 to 5, date not in the future (Riyadh date), text not blank, name not blank.

### ReviewsSummary (the overall rating; a single row, `pk=1`, same `get_solo()` pattern as `DoctorsSettings`)

| Field | Type | Notes |
|---|---|---|
| rating | DecimalField(2,1), optional | 0.0 to 5.0, one decimal, e.g. 3.9. Blank hides the whole summary line. |
| review_count | PositiveIntegerField, optional | The total number of Google reviews, e.g. 1800. Blank hides the count. |
| google_reviews_url | URLField(500), optional | The "Read our Google reviews" link (https only). Blank hides the button. |
| write_review_url | URLField(500), optional | "Write a review" link (Google gives one in the business profile). Blank hides it. |
| updated_at | DateTime | Auto; shown read-only in the admin ("Last edited"). |

Rules:
- The summary line shows only when `rating` **and** `review_count` are both set (a rating without a count, or the reverse, is not shown). Validation message explains this.
- `review_count` display helper: below 1,000 the exact number (`742`); from 1,000 a rounded "k" form with one decimal that drops a trailing ".0" (`1,800` gives `1.8k`, `2,000` gives `2k`, `12,340` gives `12.3k`); Arabic uses Arabic digits and the word "ألف" instead of "k" (`1.8 ألف`, with the decimal separator "٫"). The exact number goes in a `title` and in the stars `aria-label`/visually hidden text.
- Google URLs are validated as `https://` and the host must be a Google domain (`google.com`, `g.page`, `goo.gl`, `maps.app.goo.gl`, `search.google.com` and `google.com.sa`); otherwise a clear error (guards against a typo sending patients somewhere else). Q3 asks whether to allow any https link.

## 4. Admin

- `GoogleReview`: list shows stars (as text "★★★★★"), author, date, a 60-character text excerpt, active, sort order; filters by rating and active; `list_editable` active and sort order; search author and text; a large text area (rows 6) with the help text "Paste the review exactly as it appears on Google. Do not change the wording, rating or date."; date field with the calendar picker; delete for superusers only.
- `ReviewsSummary`: single-row admin like `InsuranceSettingsAdmin` (add allowed only when no row exists, no delete); fieldsets "Overall rating" (rating, review_count) with a live example preview "3.9 out of 5 · 1.8k Google reviews", and "Links" (google_reviews_url, write_review_url); read-only "Last edited". A warning message in the admin when the summary was last edited more than 90 days ago (Q4).
- The section is shown when there is at least one active review. If only the summary or link exist but there are no reviews, the section is omitted (no empty box); the footer link to Google Maps stays as it is.

## 5. Visual design and layout

CSS variables on `.rv-section`:

```
--rv-bg: #ffffff;  --rv-ink: #0e3550;  --rv-muted: #4f6b73;  --rv-accent: #0b7f70;
--rv-star: #e8a317;  --rv-star-empty: #d9dee3;  --rv-card-border: rgba(14,53,80,.14);
--rv-radius: 26px;  --rv-gap: 20px;
```

- Section padding about 6rem; white background. Eyebrow, H2 styled like Departments and Gallery (accent dash, `clamp(2.2rem, 4.6vw, 3.6rem)` H2, letter-spacing -0.03em; Arabic: no uppercase, letter-spacing 0, line-height 1.3). The three heading rules are copied into `reviews.css` for now (same decision as Gallery; sharing later).
- **Summary line** under the H2 (new): five stars filled to the rating (partial fill for 3.9 via a clipped overlay, not rounded) followed by bold "3.9" and "out of 5 · 1.8k Google reviews"; inline with the heading's start edge, muted text, wraps on phones. Hidden when the summary is incomplete (3).
- **Card** `.rv-card`: white, 1px outline border, radius 26px, padding 24px 26px, no heavy shadow (the reference is flat), equal heights; stars row (gold `★`, empty stars grey, 18 px) then review text (muted, line-height 1.65, 4-line clamp in the row and full text in the "View all" grid) then the footer line "Name · date" in smaller muted text (name semibold). Text and name use `dir="auto"` so an English review reads correctly on the Arabic page and the reverse.
- Cards row: three columns at 1200 px and above, two at 768 px, one at phone width. Three reviews or fewer: static grid. **Four or more**: the shared slider (`slider.js`: arrows, glide, status line, "View all reviews" grid), same behaviour as Departments and Gallery.
- **Button** "Read our Google reviews ↗": centred outline pill (white background, navy text, 1px border, radius 999px, min height 48 px, weight 600, small external-link arrow that mirrors in RTL), `target="_blank"`, `rel="noopener noreferrer"`, hover lift 2 px (always on; the site ignores OS reduced-motion). Optional second link "Write a review" as a plain text link beside it when set.
- Stars are inline SVG (no icon font, no network request).

## 6. Behaviour and empty states

- No active reviews: the section is omitted. A database error: omitted and logged.
- Rating 1 to 3 star reviews may be pasted too (honesty rule in 0); nothing filters them.
- Text longer than the clamp is cut with an ellipsis in the row and shown in full in "View all" mode (no per-card "Read more" in the first version).
- Review text is escaped (never `|safe`); line breaks rendered with `|linebreaksbr` after escaping.
- Counts and dates are formatted at build time per language; cached per language.

## 7. SEO and accessibility

- Real, crawlable text in the page (reviews are in the HTML, not loaded by script). H2 for the section, no heading level skipped; cards are `article`/`li` inside a list.
- **No `aggregateRating`/`Review` JSON-LD** (0). Do not claim ratings in the meta description.
- Each card's stars have an accessible name "Rated 5 out of 5" (`role="img"` + `aria-label`); the decorative star glyphs inside are `aria-hidden`. The summary line is plain text, so screen readers read "3.9 out of 5, 1.8k Google reviews"; the partial-star graphic is `aria-hidden`.
- External links: visible text, `rel="noopener noreferrer"`, and a visually hidden "(opens in a new tab)".
- Contrast: gold stars on white are decorative with the rating also in text (so the 3:1 non-text contrast is not the only cue); muted text at least 4.5:1.
- Slider mode: same keyboard and live-region behaviour as Departments.

## 8. Privacy and policy notes

- Reviews on Google are public and show the name the reviewer chose; copying a name and text beside the review's rating is normal, but if a patient asks to be removed, staff untick **Is active** or delete the row.
- Do not paste medical details that identify a patient beyond what the review already says; staff can mark such a review inactive.
- Do not alter reviews or select only positive ones while quoting the overall score (see 0).

## 9. Tests (when implemented)

- Model: rating range, future date rejected, blank name/text rejected, summary singleton (`pk=1`, `get_solo`), rating without count rejected, URL host and https validation, `review_count` formatting (742, 1000, 1800 gives `1.8k`, 2000 gives `2k`, 12340 gives `12.3k`, Arabic digits and "ألف").
- Builder: `None` with no active reviews or `DatabaseError`; inactive hidden; order (sort_order, then newest first); summary hidden when incomplete; links hidden when blank; EN and AR date formats; partial star fill 3.9 gives 78 %; cache cleared on save/delete of either model.
- Page: section present on `/` and `/ar/` only with active reviews; heading text per language; no "TODO" or testimonial placeholder text; old testimonials gone; `id="testimonials"` once; Google button has `target="_blank"` and `rel="noopener noreferrer"`; review text escaped (a `<script>` in a review is not executed); no `aggregateRating` in the page; more than three reviews give slider markup.
- Admin: add review; add summary only once; no delete of the summary; non-superuser cannot delete reviews; validation messages.
- Browser (headless Chrome, EN/AR at 1400/800/375): card proportions vs `Capture.PNG`, summary line wrapping, RTL mirroring, no horizontal overflow, slider mode, no console errors.

## 10. Acceptance criteria

1. Staff can paste a Google review (name, stars, date, text) in the admin and see it on the home page after saving, with no code change.
2. The section matches the reference: eyebrow, large heading, three outline cards with gold stars, text and "name · date", and a centred "Read our Google reviews ↗" button.
3. The overall line shows exactly what staff entered, like "3.9 out of 5 · 1.8k Google reviews", with partial stars, and disappears if the rating or count is missing.
4. The Google link opens the reviews page in a new tab; it is hidden when no link is set.
5. Works in English and Arabic (labels, digits, dates, direction, mirroring); reviews keep their own language.
6. No structured-data rating markup is added; no TODO placeholders remain in this area.
7. More than three reviews give the slider with "View all reviews".
8. Existing tests pass; new tests cover section 9.

## 11. Open questions (defaults used if unanswered)

- **Q1** Should staff be able to add an Arabic translation of an English review (and the reverse)? Default: no, one text per review, shown as written.
- **Q2** Date shown as the exact date ("12 Mar 2026") or Google's relative style ("2 months ago")? Default: the exact date.
- **Q3** Restrict the Google links to Google domains? Default: yes (section 3).
- **Q4** Show a "last updated" note or admin warning for the summary numbers? Default: admin-only warning after 90 days; nothing public.
- **Q5** Use the Google logo next to the summary? Default: no (text only), to stay clear of brand rules.
- **Q6** Show a "Write a review" link as well? Default: yes, only when its URL is filled in.
- **Q7** Slider threshold: four or more reviews? Default: yes, same as Gallery.

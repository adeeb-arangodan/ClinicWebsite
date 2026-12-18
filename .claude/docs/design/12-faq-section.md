# FAQ section ("Before you visit.", database-driven, bilingual): implementation plan

Status: plan, nothing implemented. Spec: `.claude/docs/spec/faq-section-spec.md` (read it first; it follows `Capture.PNG`: two columns, heading left, flat question list with "+" icons right, mint background). One piece of work, one commit.

## 0. Findings that shape the design

1. Today `partials/section_faq.html` loops over `site.faq` (`SITE['faq']`, `views.py` lines 49 to 56: six English questions with "TODO" answers, a full-width stock Bootstrap accordion). The `/ar/` page shows the same English text. `index.html` includes the partial (line 74). No navbar link; the only other reader of `SITE['faq']` is the JSON-LD builder.
2. The `FAQPage` JSON-LD is built in `_build_jsonld(base_url, doctors=())` (`views.py` line 71, the `faq` dict at lines 110 to 117) from `s['faq']`; it is called from `index()` (line 405) and is language independent (the Arabic page carries English FAQ markup today). Change: pass the FAQ data in so the markup uses the same rows and language as the visible text; no `FAQPage` node when there are no items.
3. Reuse, do not rewrite: the cache pattern of `departments.py` / `reviews.py` (`_raw(lang)` cached 3600 s, receiver clears `faq_raw:<lang>`); admin registration by an import at the end of `admin.py`; the heading rules copied with a `fq-` prefix (as for Gallery and Reviews, no change to shipped CSS); the mint background recipe of `departments.css` (`linear-gradient(180deg, #eaf7f4, #dff1ee)` plus a soft white glow); Bootstrap collapse, already loaded for the navbar, so **no new JS**.
4. Bootstrap's accordion markup and `data-bs-parent` stay (one open at a time, first item open). Only the layout and the CSS change: the icon is replaced by a CSS "+" / "-", the open state loses the blue background, and the list becomes flat rows with dividers. Ids become stable per item: `fq-h-<pk>` and `fq-c-<pk>`.
5. The reference list differs from the old six questions: Do I need an appointment? / What should I bring for an Iqama medical? / How long does a medical certificate take? / Do you accept insurance? / Where is the clinic located? / How do I receive my lab report? Only three have answers we can state (appointment text is the reference's own sentence; insurance and location are pointers to existing sections); the other three are seeded **inactive**. If nothing is active the section and the JSON-LD node disappear.

## A. Model (`models.py`, migration `00NN_faq_schema`, generated)

Constants: `FAQ_CACHE_KEYS = [f'faq_raw:{lang}' for lang in ('en', 'ar')]`, `FAQ_QUESTION_MAX = 200`, `FAQ_ANSWER_MAX = 1200`.

**`FaqItem`**: `question_en` (200), `question_ar` (200, blank), `answer_en` (TextField, validator max 1200), `answer_ar` (TextField, blank, same validator), `sort_order` (default 0), `is_active` (default True), `created_at`, `updated_at`. `Meta.ordering = ('sort_order', 'id')`, `verbose_name = 'FAQ item'`.

`clean()`: strip all four texts; English question and answer required; Arabic question and answer **both filled or both blank** (error on the missing one); length limits.

One `post_save`/`post_delete` receiver on `FaqItem` clears `FAQ_CACHE_KEYS`.

**Data migration `00NN+1_seed_faq`** (idempotent, `get_or_create` by `question_en`, created with `objects.create` so blank answers are allowed at the database level; the admin form enforces real text when someone edits and activates an item): the six reference questions, `sort_order` 1 to 6.
- Active: appointment (answer: "Walk-ins are welcome during opening hours. For a specific doctor, please confirm availability on WhatsApp first."), insurance (pointer to the Insurance section and a note to confirm a plan by phone or WhatsApp), location (Riyadh, pointer to the map and directions in Contact, no street address).
- Inactive with blank answers: Iqama medical documents, medical certificate time, lab report delivery.
- Arabic drafts for the three active items and the six Arabic questions (flagged for native review). No "TODO" text anywhere.

## B. Builder `landingpage/faq.py` (new)

- `paragraphs(text)`: split on blank lines, collapse whitespace inside each paragraph but keep single newlines as `\n` (rendered as `<br>`); return a list (empty for blank text).
- `_raw(lang)` (cached): active items in model order; for `ar` skip items whose Arabic pair is blank (never fall back to English); per item `{id, question, paragraphs, plain}` where `plain` is the paragraphs joined with a space (the JSON-LD answer text).
- `get_faq_section(lang, ui)` returns `{eyebrow, heading, subtitle, items, count}` or `None` (nothing active for the language, or `DatabaseError`, logged). Which item is open is decided by `forloop.first` in the template.
- `faq_jsonld(section)` returns the `FAQPage` dict or `None`:
  `{'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': plain}}]}`.

## C. Strings and view

- `UI['en']` and `UI['ar']` in `views.py`: `fq_eyebrow` ("Good to know" / "مفيد أن تعرف"), `fq_heading` ("Before you visit." / "قبل زيارتك."), `fq_subtitle` ("A few quick answers to help you plan your visit." / "إجابات سريعة تساعدك على التخطيط لزيارتك.").
- `index()`: `faq_section = get_faq_section(lang, UI[lang])`; add `'faq_section': faq_section` to the context; call `_build_jsonld(base_url, doctors_jsonld, faq_jsonld(faq_section))`.
- `_build_jsonld(base_url, doctors=(), faq=None)`: remove the `faq` dict built from `s['faq']`; append `_jsonld(faq)` only when `faq` is not `None`. Remove `SITE['faq']`.

## D. Templates and static

- Rewrite `partials/section_faq.html`:
  `{% if faq_section %}<section id="faq" class="fq-section" aria-labelledby="faq-title" lang dir>` with `<div class="container fq-container"><div class="fq-grid">`:
  - left: `<div class="fq-head">` containing `<p class="fq-eyebrow">`, `<h2 id="faq-title" class="fq-title">`, `<p class="fq-subtitle">`;
  - right: `<div class="accordion fq-list" id="faqAccordion">` of items: `<div class="accordion-item fq-item"><h3 class="accordion-header" id="fq-h-{{ it.id }}"><button class="accordion-button fq-q{% if not forloop.first %} collapsed{% endif %}" type="button" data-bs-toggle="collapse" data-bs-target="#fq-c-{{ it.id }}" aria-expanded aria-controls dir="auto"><span>{{ it.question }}</span></button></h3><div id="fq-c-{{ it.id }}" class="accordion-collapse collapse{% if forloop.first %} show{% endif %}" aria-labelledby data-bs-parent="#faqAccordion"><div class="accordion-body fq-a" dir="auto">` then `{% for p in it.paragraphs %}<p>{{ p|linebreaksbr }}</p>{% endfor %}`.
- Escaping: values are auto-escaped; `linebreaksbr` only adds `<br>` to escaped text; never `|safe`.
- `static/css/faq.css` (prefix `fq-`):
  - Variables on `.fq-section` (spec section 5); mint gradient with the white glow; heading rules copied from `departments.css` / `gallery.css`.
  - `.fq-grid`: single column; at 992 px and wider `grid-template-columns: 5fr 7fr`, `column-gap: 64px`, `align-items: start`; `.fq-head` `position: sticky; inset-block-start: 96px`. Direction mirrors automatically in RTL.
  - Override Bootstrap's accordion custom properties on `.fq-list`: `--bs-accordion-bg: transparent`, `--bs-accordion-border-width: 0`, `--bs-accordion-border-radius: 0`, `--bs-accordion-active-bg: transparent`, `--bs-accordion-active-color: var(--fq-ink)`, `--bs-accordion-btn-color`, `--bs-accordion-btn-focus-box-shadow: none`, `--bs-accordion-btn-padding-x: 0`, `--bs-accordion-btn-padding-y: 28px`, `--bs-accordion-body-padding-x: 0`; `--bs-accordion-btn-icon` and `--bs-accordion-btn-active-icon` set to `none`, and `.accordion-button::after` redrawn as the green "+" (two 2 px bars in a 18 px box via a `background` with two linear gradients) that becomes "-" on `:not(.collapsed)` (hide the vertical bar); `margin-inline-start: auto` and no rotation (Bootstrap rotates the default icon; set `transform: none`).
  - Rows: `.fq-item` has `border: 0; border-block-end: 1px solid var(--fq-divider); background: transparent`, last item without a divider; question text 1.1 to 1.2 rem, weight 600, navy; hover colour accent (150 ms); `:focus-visible` 3 px accent outline with offset; answer muted, line-height 1.7, `max-inline-size: 62ch`, padding-block-end 28 px; `overflow-wrap: anywhere`; Bootstrap's 250 ms collapse transition kept (the site ignores OS reduced-motion, so no override).
  - Phones: padding 22 px, text 1.05 rem.
- `base.html`: `{% if faq_section %}<link rel="stylesheet" href="{% static 'css/faq.css' %}">{% endif %}`.

## E. Admin `landingpage/admin_faq.py` (new, imported at the end of `admin.py`)

`FaqItemAdmin`: list display `question_en`, `has_arabic` (boolean icon via `@admin.display(boolean=True)`), `is_active`, `sort_order`; `list_editable` `is_active`, `sort_order`; filters `is_active` and a custom "has Arabic" filter; search over the four text fields; fieldsets English, Arabic, Visibility; text areas rows 6 (`formfield_for_dbfield`); help text "Plain text. Keep it short (20 to 80 words). Blank line between paragraphs. State only facts that are on this website."; delete for superusers only.

## F. Tests (`tests.py`)

- `FaqModelTests`: required English pair; Arabic pair both-or-neither; length limits; stripping; ordering.
- `FaqBuilderTests`: `None` with no active items or `DatabaseError`; inactive hidden; Arabic skips items without an Arabic pair and never falls back to English; `paragraphs` (blank-line split, single newline kept, empty input); cache cleared on save/delete; ids use the primary key; `faq_jsonld` text equals the visible paragraphs joined.
- `FaqSectionTests` (page): section present in both languages with "Before you visit." / "قبل زيارتك."; `id="faq"` once; first item `show` and `aria-expanded="true"`, others collapsed; escaping (`<script>` in an answer); `<br>` for single newlines; no "TODO" in the section; "Frequently Asked Questions" and `SITE['faq']` gone; JSON-LD `FAQPage` question count equals the visible items and the text matches; no `FAQPage` when empty; Arabic JSON-LD uses Arabic text.
- `FaqSeedTests`: six reference questions exist, three active and three inactive, none contains "TODO", the appointment answer equals the reference sentence, the Arabic of the active items is filled.
- `FaqAdminTests`: pages load; add an item; Arabic pair validation message; has-Arabic tick; non-superuser cannot delete.
- The existing doctors JSON-LD test (`test_jsonld_lists_published_doctors`) and all others must still pass (192 now).

## Order of work

1. Model, migrations (schema + seed), model and seed tests.
2. Builder, `UI` strings, view and JSON-LD wiring, builder and page tests.
3. Template, CSS, `base.html`; remove `SITE['faq']`.
4. Admin and admin tests.
5. Verification below; one commit "Add editable bilingual FAQ section (Before you visit)". Do not push unless asked.

## Verification

- `py manage.py check`, `py manage.py makemigrations --check`, `py manage.py test landingpage`.
- Headless Chrome (puppeteer-core in the scratchpad), EN and AR at 1400, 800 and 375 px: compare the 1400 px screenshot with `Capture.PNG` (two columns, mint background, "+" icons, dividers, first answer open); open and close items, only one open at a time, "+" becomes "-", sticky heading column while scrolling, stacked layout at 800 and 375, RTL mirrored (heading right, list left, icon at the left end), no horizontal overflow, no console errors, a long answer and a long unbroken word wrap. Restart the dev server after shell-created rows (its cache is per process); the three seeded inactive items need temporary text to see all six rows, removed afterwards.
- Rendered HTML: view source on `/` and `/ar/` and check the `FAQPage` block against the visible text, and that no `FAQPage` is emitted when every item is inactive.
- Grep: no `site.faq`, `SITE['faq']` or "TODO" left in the FAQ code or seeded data.
- Regression: the other sections' sliders and the navbar scroll-spy are unaffected.

## Risks and open points

- The three inactive questions (Iqama documents, certificate time, lab report) need the owner's real answers; until then only three questions show. The appointment answer is the reference's wording and must be confirmed as the real policy.
- Changing `_build_jsonld`'s signature touches shared SEO code: the new argument stays optional and is covered by tests.
- The accordion icon is redrawn with CSS over Bootstrap's data-URI icon; check the closed, open, focus and RTL states in the browser.
- A sticky heading column needs `overflow: visible` on its ancestors (the mint section uses `overflow: hidden` only if needed for the glow; use a clipped pseudo-element instead so sticky still works).
- Item ids come from primary keys: deleting and re-adding an item changes its anchor.
- Arabic drafts need native review.
- Google limits FAQ rich results to authoritative government and health sites; the markup is kept only because it is harmless and mirrors visible text.
- The short H2 "Before you visit." is weaker for search than "Frequently asked questions" (spec Q8); the questions themselves carry the keywords.

## As built (notes)

- `FaqItem` (migration `0021`), seed of the six reference questions (`0022`: appointment, insurance and location active; Iqama documents, certificate time and lab report inactive with blank answers), builder `landingpage/faq.py` (`paragraphs`, `get_faq_section`, `faq_jsonld`), `section_faq.html` (two columns), `static/css/faq.css`, admin `admin_faq.py`. `SITE['faq']` is removed and `_build_jsonld(base_url, doctors=(), faq=None)` takes the `FAQPage` data from the builder (no node when empty, Arabic page now carries Arabic text).
- Validation: an item must have English question and, **when active**, an English answer and a complete Arabic pair. Inactive drafts may be incomplete; otherwise the seeded inactive rows (Arabic question, blank Arabic answer) would fail validation on every `list_editable` save in the admin (found by a test).
- The icon is a CSS "+" / "-" over Bootstrap's accordion; `margin-left: 0; margin-right: 0; margin-inline-start: auto` pushes it to the end of the row in both directions (a plain `margin-left: 0` after the logical rule had left it next to the text).
- The section uses `overflow: clip` (not `hidden`) so the sticky heading column works on wide screens.
- Checked in headless Chrome (EN/AR at 1400, 800, 375) with three temporary items (removed afterwards): two columns at 1400 (mirrored in Arabic), stacked below 992 px, one open at a time, "+" becomes "-", no horizontal overflow, no console errors.
- Tests: 207 pass (15 new).

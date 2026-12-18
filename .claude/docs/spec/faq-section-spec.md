# FAQ section ("Before you visit."): spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (Desktop). Pale mint section. **Two columns**: on the left the eyebrow "GOOD TO KNOW", the very large navy H2 "Before you visit." and a grey subtitle "A few quick answers to help you plan your visit."; on the right a flat list of questions (bold navy text, a green "+" at the end of each row, thin dividers, no boxes). The first question is open and shows its answer in grey text: "Walk-ins are welcome during opening hours. For a specific doctor, please confirm availability on WhatsApp first." Questions shown: Do I need an appointment? / What should I bring for an Iqama medical? / How long does a medical certificate take? / Do you accept insurance? / Where is the clinic located? / How do I receive my lab report?

This spec makes the FAQ **editable in the admin, in English and Arabic, and styled exactly like the reference**. It replaces the current stock Bootstrap accordion (blue open header, "Frequently Asked Questions", six answers that still say "TODO").

## 0. Findings and decisions

| Item | Today | Decision |
|---|---|---|
| Data | `SITE['faq']` in `views.py`: six English questions with `TODO` answers; no database | Move to a **`FaqItem` model** edited in the admin. Remove `SITE['faq']`. |
| Questions | Opening hours, appointment, insurance, location, packages, languages | The reference's six questions replace them (the hours question is dropped: the hours are in the Contact section and footer). Staff can add any question later. |
| Arabic | The `/ar/` page shows the **English** FAQ | Each item has English and Arabic question and answer; `/ar/` shows Arabic text. An item without an Arabic question and answer is hidden on `/ar/` (never mixed language). |
| Layout and look | Full-width Bootstrap accordion | Two-column layout from the reference (heading left, list right), flat rows with dividers and a "+" / "-" icon, mint background. Same Bootstrap collapse behaviour and markup (one open at a time, first open), so **no new JavaScript**. |
| Structured data | `FAQPage` JSON-LD built from `SITE['faq']` (`views.py` ~110) | Keep it, built from the **same database rows and language** as the visible text. Since 2023 Google shows FAQ rich results only for well-known government and health authority sites, so a clinic should not expect them; the markup is harmless and stays only because it mirrors the visible text. |
| Placeholder text | Every answer says "TODO" | No TODO text may remain. Only items whose answer is known are active (section 6). |
| Navigation | Not in the navbar, `id="faq"` | Keep `id="faq"`, same place (after Reviews, before Contact). No navbar change. |
| Location | Riyadh | "Safa Makkah" is only the clinic name. No Makkah place names in any question or answer. |
| Language mechanism | `UI['en'|'ar']` + `*_en/_ar` fields | Same as the other sections. |

## 1. Placement and wiring

- App `landingpage`. Model `FaqItem` in `models.py`; admin `admin_faq.py` imported at the end of `admin.py`; builder `landingpage/faq.py` with `get_faq_section(lang, ui)`; migrations `00NN_faq_schema` (generated) and `00NN+1_seed_faq` (data).
- Templates: replace `partials/section_faq.html` (same include in `index.html`). Static: `static/css/faq.css` (prefix `fq-`), linked from `base.html` only when the section exists. No new JS (Bootstrap collapse is already loaded for the navbar).
- The JSON-LD builder in `views.py` takes the FAQ from the builder (visible items and markup cannot drift apart); no `FAQPage` node when there are no items.
- Cache `faq_raw:<lang>` (3600 s), cleared by a save/delete receiver, like the other sections.
- Keep a `.container` child so the site-wide slide-up (`site.js`) still applies.

## 2. Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) | Used in |
|---|---|---|---|
| fq_eyebrow | Good to know | مفيد أن تعرف | section |
| fq_heading | Before you visit. | قبل زيارتك. | section (H2) |
| fq_subtitle | A few quick answers to help you plan your visit. | إجابات سريعة تساعدك على التخطيط لزيارتك. | section |

Questions and answers come from the database. (The H2 is deliberately short; the search keywords live in the questions and answers. Q8 asks whether to use a more descriptive heading.)

## 3. Data model

### FaqItem

| Field | Type | Notes |
|---|---|---|
| question_en | CharField(200) | Required. A real question ending with "?". |
| question_ar | CharField(200) | Required for the item to show on `/ar/`. |
| answer_en | TextField (max 1200) | Required. Plain text; a blank line starts a new paragraph. Recommended 20 to 80 words (the reference answer is two short sentences). |
| answer_ar | TextField (max 1200) | Required for the item to show on `/ar/`. |
| sort_order | PositiveIntegerField | Lower first. Default 0. |
| is_active | Boolean (default True) | Inactive items are hidden but kept. |
| created_at / updated_at | DateTime | Auto. |

Rules:
- `clean()`: English question and answer required; the Arabic pair must be **both filled or both blank**; strip whitespace; length limits.
- No HTML in answers: the text is escaped; paragraphs are split on blank lines into `<p>` elements; single newlines become `<br>`. (Q2 asks about links, e.g. a WhatsApp link.)
- Order: `sort_order`, then `id`. No slug or category (Q1).

## 4. Admin

- `FaqItemAdmin`: list shows the English question, whether an Arabic version exists (tick icon), active, sort order; `list_editable` active and sort order; search question and answer text in both languages; filter by active and by "has Arabic"; fieldsets **English**, **Arabic**, **Visibility**; answer text areas with 6 rows and help text "Plain text. Keep it short (20 to 80 words). Leave a blank line between paragraphs. State only facts that are on this website."; delete for superusers only.
- Reminder in the admin: facts (walk-in policy, insurers, turnaround times) must be kept in step with the rest of the site and the clinic's real practice (Q5).

## 5. Visual design and layout

CSS variables on `.fq-section`:

```
--fq-bg: linear-gradient(180deg, #eaf7f4 0%, #dff1ee 100%);   /* pale mint, as Departments */
--fq-ink: #0e3550;  --fq-muted: #4f6b73;  --fq-accent: #0b7f70;
--fq-divider: rgba(14,53,80,.08);  --fq-gap: 64px;
```

- Section: padding about 6rem (3.5rem on phones), mint gradient background with a soft white glow at the top start corner like Departments; `overflow: hidden`.
- **Grid**: at 992 px and wider, two columns inside the 1240 px container: left about 5/12 (eyebrow, H2, subtitle), right about 7/12 (the list), column gap 64 px, top-aligned. The left column is `position: sticky` (top 96 px) so the heading stays beside a long list (Q6). Below 992 px: one column, heading block first, list below with 32 px between.
- Eyebrow, H2 and subtitle: same styles as Departments, Gallery and Reviews (accent dash, `clamp(2.2rem, 4.6vw, 3.6rem)` H2, letter-spacing -0.03em, line-height 1.05; Arabic: no uppercase, letter-spacing 0, line-height 1.3; subtitle 1.1rem muted, max width 40ch here). Copied into `faq.css` with the `fq-` prefix (decision as for Gallery and Reviews; sharing later).
- **List**: flat rows, no cards, no outer border. Each item is separated by a 1px divider (`--fq-divider`), the last item has none. Question row: a full-width button, start-aligned, bold 1.1 to 1.2 rem navy text (weight 600), padding 28 px 0, transparent background (also when open and when focused), no Bootstrap blue; the icon at the end of the row.
- **Icon**: a green "+" (accent, about 18 px, 2 px strokes) that becomes "-" (minus) when the item is open; drawn with CSS (two bars) or an inline SVG data URI; sits at the inline end (right in English, left in Arabic) and is `aria-hidden`.
- **Answer**: grey muted text, line-height 1.7, max width 62 ch, padding 0 0 28 px, paragraphs spaced 0.75 rem; open and close height animation 250 ms (always on; the site ignores OS reduced-motion).
- Behaviour as in the reference: the **first item open** on load, one open at a time (Bootstrap `data-bs-parent`), answers in the HTML while collapsed.
- Focus: visible 3px accent outline with offset on the question button; hover: question text shifts to the accent colour (150 ms).
- Responsive: phones use padding 22 px 0 per row and 1.05 rem text; no horizontal overflow (`overflow-wrap: anywhere`).
- RTL: logical properties only (`padding-inline`, `margin-inline-start: auto` for the icon, `inset-inline`); `dir="auto"` on questions and answers so a stray English word or phone number does not reorder; in Arabic the heading column sits on the right and the list on the left (the grid mirrors by direction).

## 6. Seed (data migration)

Idempotent (by English question), `sort_order` 1 to 6, in the order of the reference. Only items whose answer is known are active:

| Question | Seeded answer (draft EN and AR) | Active |
|---|---|---|
| Do I need an appointment? | "Walk-ins are welcome during opening hours. For a specific doctor, please confirm availability on WhatsApp first." (the reference text; the owner confirms it is the real policy, Q5) | Yes |
| What should I bring for an Iqama medical? | Blank (document list unknown) | **No** |
| How long does a medical certificate take? | Blank (turnaround unknown) | **No** |
| Do you accept insurance? | Points to the Insurance section on this page and says to contact the clinic by phone or WhatsApp to confirm a specific plan | Yes |
| Where is the clinic located? | Says the clinic is in Riyadh and points to the map and directions in the Contact section (no street address until the real one is supplied) | Yes |
| How do I receive my lab report? | Blank (delivery method unknown) | **No** |

Arabic texts are drafts for native review. No seeded text contains "TODO". Staff write and activate the three inactive items in the admin. If no item is active the section is omitted.

## 7. Behaviour and empty states

- No active items for the language: the section is omitted entirely (also no `FAQPage` JSON-LD for that language). A database error: omitted and logged.
- On `/ar/`, items missing an Arabic version are skipped, never shown in English.
- Item ids in the HTML are stable (`fq-h-<pk>` / `fq-c-<pk>`), so a link such as `/#fq-c-3` can be shared (Q7: auto-open that item).

## 8. SEO and accessibility

- Each question is a real `<h3>` containing the toggle `<button>` (`aria-expanded`, `aria-controls`); the section has an `<h2>` and `aria-labelledby`. No heading level is skipped.
- Visible answers equal the JSON-LD answers (same plain text, paragraphs joined by a space). The `FAQPage` node is rendered per language from the same builder.
- Keyboard: Tab to a question, Enter or Space toggles (Bootstrap), visible focus ring.
- Contrast: question text navy on mint above 10:1; answer text `#4f6b73` on mint at least 4.5:1; the green "+" is decorative (the state is in `aria-expanded`).
- The icon must not be the only open/closed cue for assistive tech: `aria-expanded` carries the state.
- Answers state clinic logistics and services only, no medical advice; keep them short and factual, no keyword stuffing.

## 9. Tests (when implemented)

- Model: required English pair; Arabic pair both-or-neither; length limits; whitespace stripping; order.
- Builder: `None` with no active items or `DatabaseError`; inactive hidden; Arabic skips items without an Arabic pair and never falls back to English; paragraph splitting and `<br>`; cache cleared on save and delete; ids use the primary key.
- Page: section present in both languages with the reference headings ("Before you visit." / "قبل زيارتك."); `id="faq"` once; first item `show` with `aria-expanded="true"`, the rest collapsed; answers escaped (a `<script>` in an answer is not executed); no "TODO" in the section; the old "Frequently Asked Questions" heading and `SITE['faq']` gone; JSON-LD `FAQPage` question count equals the visible items and the text matches; no `FAQPage` when empty; the Arabic page's JSON-LD uses Arabic text.
- Seed: the six reference questions exist, three active and three inactive; none contains "TODO"; the appointment answer equals the reference text.
- Admin: add an item; Arabic pair validation message; has-Arabic tick; non-superuser cannot delete.
- Browser (headless Chrome, EN/AR at 1400/800/375): two columns at 1400, stacked at 800 and 375, "+" turns to "-" when open, one open at a time, sticky heading column, dividers, RTL mirrored, no horizontal overflow, no console errors; compare the 1400 px screenshot with `Capture.PNG`.

## 10. Acceptance criteria

1. Staff can add, edit, reorder, hide and delete FAQ items in English and Arabic in the admin with no code change.
2. The section matches the reference: mint background, "GOOD TO KNOW" eyebrow, large "Before you visit." heading and subtitle on the left, flat question rows with green "+" icons and dividers on the right, the first answer open, grey answer text.
3. One item open at a time; the "+" becomes "-" on the open row; answers are in the HTML when collapsed.
4. The Arabic page shows Arabic questions and answers only (mirrored layout); items without Arabic are hidden there.
5. No "TODO" text remains; items that lack real answers are inactive.
6. The `FAQPage` JSON-LD matches the visible items for each language and is absent when there are none.
7. Existing tests pass; new tests cover section 9.

## 11. Open questions (defaults used if unanswered)

- **Q1** Group questions into categories? Default: no, one flat list.
- **Q2** Allow links in answers (for example a WhatsApp link in the appointment answer)? Default: no, plain text only.
- **Q3** First item open on load? Default: yes, as in the reference.
- **Q4** Add a "Still have a question?" line with WhatsApp and phone buttons under the list? Default: no (not in the reference).
- **Q5** Who confirms the walk-in policy and the answers, and should answers reuse live values (`{phone}`, `{hours}`)? Default: typed text, owner confirms once.
- **Q6** Sticky heading column on desktop? Default: yes.
- **Q7** Open the matching item when the page is opened with `#fq-c-<id>`? Default: no, the link only scrolls.
- **Q8** Use a more descriptive H2 such as "Frequently asked questions" (better for search) with "Before you visit." as the eyebrow instead? Default: no, follow the reference.

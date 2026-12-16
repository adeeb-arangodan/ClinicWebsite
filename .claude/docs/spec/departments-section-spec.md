# Departments / medical services section: restyle spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (light mint section, eyebrow "WHAT WE OFFER", very large dark-navy H2, grey subtitle, three white cards in a row, each with a coloured gradient bar on top, a rounded gradient icon tile, title, two-line description and an "Enquire" text link in the reference, which this spec replaces with "More details"; circular white arrows half-overlapping the left and right card edges; centered white "View all" pill with a down arrow).

Replaces the plain Bootstrap card grid in `partials/section_services.html`. Same slider, glide and "View all" behaviour as the Health Checkup Packages section (`packages-section-spec.md`, sections 6 and 7), with a lighter card.

## 0. Corrections and decisions

| Item | Decision |
|---|---|
| **Location**: the clinic is in **Riyadh**. "Makkah" is only part of the clinic name ("Safa Makkah Polyclinic 2"). The code currently uses Makkah as city, region, coordinates, SEO title/description/H1, FAQ and service texts | Fix everywhere (section A of the plan; listed in 10). Nothing in this section may name Makkah as a place. The clinic name stays unchanged. |
| Heading | H2 **"Our Medical Services"** (AR "خدماتنا الطبية"), no location in the heading. The clinic name and Riyadh sit in the subtitle for SEO. |
| Today's data | `SITE['services']` (six English-only entries with "TODO" text) moves to the database as a `Department` model. Remove `SITE['services']` and the `site.services` loop. |
| **Existing model** | A `Department` model already exists (Doctors filter chips: names, slug, sort_order, is_active). This spec **extends it** with the fields below instead of creating a new model; card visibility uses a new flag `show_in_services` because `is_active` already means "has a filter chip". See `design/09-departments-section.md`. |
| Section id `#services`, order on the page (Service enquiry, Doctors, **Departments**, Insurance, Packages, ...) | Keep both. Navbar, footer and links keep working. |
| Language mechanism | `UI['en'|'ar']` dictionaries + `*_en/_ar` fields (no Django i18n), like Doctors, Insurance and Packages. |
| WhatsApp | Each department has its **own WhatsApp number** (optional; blank = the clinic default from `default_whatsapp()`). It is **not used on the card**. The card action is "More details"; the Enquire button and its message text will be hard-coded on the details page later, using this number. Reuse `whatsapp.normalize_whatsapp`, `serviceenquiry.default_whatsapp()` and `build_wa_link(number, message)` then. |
| "Choose your service" section (`ServiceEnquiryItem`) | Unchanged; different job (quick buttons). Q1 asks about merging later. |

## 1. Placement and wiring

- App `landingpage`. Model `Department` in `models.py`; admin `admin_departments.py` imported at the end of `admin.py`; builder `landingpage/departments.py` with `get_departments_section(lang, ui)`; migrations `0015_departments_schema` (generated) and `0016_seed_departments` (data).
- Templates: `partials/section_departments.html` (replaces `section_services.html`, included from `index.html` at the same place), `partials/department_card.html`, `partials/dp_icon.html`.
- Static: `static/css/departments.css`; JS: shared slider. Recommendation: extract the generic part of `packages.js` (glide, leading-card tracking, arrows, keyboard, View all, autoplay) into `static/js/slider.js` configured by data attributes (`data-slider`, `data-autoplay`, ids via `aria-controls`), keep only the modal in `packages.js`. Linked from `base.html` only when a slider section exists. Re-run the packages tests after the refactor (Q2).
- Keep a `.container` child so the site-wide slide-up (`site.js`) still applies.
- CSS prefix `dp-` (`dp-section`, `dp-track`, `dp-card`, ...) to avoid clashing with `pk-`, `se-`, `dr-`.

## 2. Hard-coded strings (`UI[lang]` in `views.py`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) | Used in |
|---|---|---|---|
| dp_eyebrow | What we offer | ما نقدمه | section |
| dp_heading | Our Medical Services | خدماتنا الطبية | section (H2) |
| dp_subtitle | From everyday consultations to medical certificates, diagnostic services and pharmacy support, {clinic} in {city} makes your visit simpler. | من الاستشارات اليومية إلى الشهادات الطبية والخدمات التشخيصية والصيدلية، يجعل {clinic} في {city} زيارتك أسهل. | section |
| dp_more | More details | مزيد من التفاصيل | card link |
| dp_view_all / dp_show_less | View all / Show less | عرض الكل / عرض أقل | button |
| dp_slider_label | Our medical services | خدماتنا الطبية | track `aria-label` |
| dp_prev / dp_next | Previous services / Next services | الخدمات السابقة / الخدمات التالية | arrows |
| dp_position | Showing services {from} to {to} of {total} | عرض الخدمات {from} إلى {to} من {total} | live region |
| dp_more_aria | More details about {name} | مزيد من التفاصيل عن {name} | link `aria-label` |

`{clinic}` and `{city}` come from `SITE` (`name`, `city` = Riyadh); the Arabic clinic and city names come from `UI` (never typed twice).

## 3. Visual design

CSS variables on `.dp-section` (one place); values read from the reference, to be fine-tuned in the browser.

```
--dp-bg: linear-gradient(180deg, #e9f6f3 0%, #dff1ee 100%);   /* pale mint */
--dp-ink: #0e3550;  --dp-muted: #4f6b73;  --dp-accent: #0b7f70;
--dp-card: #ffffff; --dp-radius: 22px;
--dp-shadow: 0 10px 30px rgba(14,53,80,.08);  --dp-shadow-hover: 0 16px 38px rgba(14,53,80,.14);
```

- Section: padding about 6rem; background above; `overflow: hidden` only on the section; track bottom padding keeps card shadows unclipped (as in packages).
- Eyebrow: small uppercase, letter-spacing .12em, weight 700, accent colour, a short accent dash before it. Arabic: no uppercase, `letter-spacing: 0`.
- H2: `clamp(2.2rem, 4.6vw, 3.6rem)`, weight 700, letter-spacing -0.03em, line-height 1.05, navy, start-aligned. Arabic: normal letter-spacing, line-height 1.3.
- Subtitle: 1.05-1.15rem, muted, max width about 60ch.
- Card `.dp-card`: white, radius 22px, 1px border `rgba(14,53,80,.06)`, soft shadow, padding 28px, a 4px gradient bar on the top edge (`::before`, the card's accent gradient), a faint white-to-mint tint toward the bottom, equal heights. Hover: lift 4px + deeper shadow, 200 ms (always on; the site ignores OS reduced-motion).
- Icon tile `.dp-icon`: 64px square, radius 16px, accent gradient, soft coloured shadow, white 28px line icon (decorative, `aria-hidden`).
- **Card content (only this): icon tile, department name (h3, 1.4rem, weight 600, navy), main description (1rem, muted, clamped to 3 lines in the slider, full in grid), "More details" link.** The sub description is never shown on the card.
- "More details" link (`.dp-more`): accent colour, weight 600, text + an arrow that nudges 3px on hover (mirrored in RTL). A link to the department page (same tab), not a button. Hit area at least 44px tall.
- Accent palette (fixed list so contrast stays safe): green `#1fae8a`-`#3cc99a` (reference card 1), blue `#1b7fb8`-`#2aa6c9` (2), orange `#ee7b3a`-`#f4a94a` (3), purple `#6a5acd`-`#8f7cf0`, rose `#d6457a`-`#f0709a`, teal `#0f8b94`-`#35b6b0`. Blank accent cycles by position: green, blue, orange, purple, rose, teal.
- Arrows: 44px white circles, soft shadow, chevron, centered vertically on the track and overlapping the track edge by half their width (`inset-inline-*: -22px`); disabled at the ends; hidden below 576px (as in packages); swipe works.
- "View all": centered white pill, 1px border, radius 999px, label + down arrow (rotates for "Show less").
- Visible cards: 3 at >= 1200px, 2 at 768-1199px, 1.15 (peek) below 768px.

### Icons

Fixed set of inline SVGs chosen by key in the admin (no icon font, no extra request): heart, sparkle, person-hand, stethoscope, tooth, baby, skin-droplet, pregnancy, flask, x-ray, pill, eye-glasses, certificate, ambulance, calendar. One include `dp_icon.html` with an `{% if %}` chain; default heart. Adding an icon later = a template branch + a `choices` entry.

## 4. Behaviour

As packages (spec 6 and 7), restated where different:

- Slider: scroll-snap track, JS glide 550 ms easeOutCubic, one card per click, swipe, Left/Right (mirrored in RTL), Home/End, live region ("Showing services 2 to 3 of 9", Arabic digits in AR).
- No dark "active card" style: all cards white. Leading-card tracking is kept for the live region and arrows.
- Autoplay off for this section (`data-autoplay="0"`): the cards are reading content (Q3).
- View all: grid 3 / 2 / 1 columns, arrows hidden, full descriptions, button "Show less"; hidden when everything already fits.
- RTL via logical properties; scroll math uses `Math.abs(scrollLeft)`.

## 5. Data model and admin

`Department` (ordered by `sort_order, id`):

| Field | Type | Rules |
|---|---|---|
| name_en / name_ar | CharField(80) | English required; Arabic required when active |
| slug | SlugField, unique | auto from English name (reuse `_unique_slug` from the packages model code); stable, used by the future page URL; editable only on create (changing it breaks future links, so it is read-only afterwards) |
| main_description_en / main_description_ar | CharField(200) | **shown on the card**; plain text, no links; Arabic required when active |
| sub_description_en / sub_description_ar | TextField, blank | **not shown yet.** Several paragraphs; a blank line separates paragraphs. For the future department page. Plain text (no HTML), max 8000 chars |
| image | ImageField, blank (`upload_to="departments/"`) | **Not shown on the card.** For the future department page (hero/banner). PNG, JPEG or WEBP, at most 2 MB, at least 1200 px wide (validator modelled on `validate_package_ad`, reusing `LOGO_FORMATS`); one image for both languages |
| image_alt_en / image_alt_ar | CharField(160), blank | alt text for the future page; required (English, and Arabic when active) if an image is set, since an image without alt text is not allowed; leave both blank when there is no image |
| icon | CharField choices, default heart | list in 3 |
| accent | CharField choices, blank | blank = by position |
| whatsapp_number | CharField(15), blank | normalised by `normalize_whatsapp` (digits with country code, validated like the other models); blank = clinic default. Stored and exposed as `whatsapp` (own number, else `default_whatsapp()`, else None) in the builder; not rendered on the card. No message fields: the message is hard-coded on the future page |
| is_active | Boolean, default True | hide without deleting |
| sort_order | PositiveInteger | lower first |
| created_at / updated_at | DateTime | |

- Image handling: on save, `imaging.py` builds web variants like the package flyers (generalise `make_ad_variants(src, dest_stem, widths)`; widths 800 and 1600, `webp` + `jpg`, stored as `<slug>-800.webp`, `<slug>-1600.jpg`, ...), and `Department.image_urls()` returns them for the future page (`<picture>` with webp then jpg fallback). Replacing or clearing the image, or deleting the department, removes the old files (same `post_delete` cleanup pattern as `HealthPackage`). The original upload is kept only if needed to regenerate. The builder exposes `image` (urls + alt) in the card dict but the card template does not render it; no image request is made by the home page. Admin shows a small preview thumbnail and the size/format help text.
- `Department.sub_paragraphs(lang)`: splits the (language, else English) sub description on blank lines, strips, drops empties. Used by the future page; covered by tests now.
- Admin `DepartmentAdmin`: list_display name, icon, accent, is_active, sort_order, "has details" (sub description filled); `list_editable` is_active and sort_order; search by names; fieldsets: **Card** (names, main descriptions EN/AR), **Look** (icon, accent), **Department page image (coming later)** (image + alt EN/AR, with preview and the help text "Not shown on the website yet."), **Contact** (whatsapp_number, help text "Leave blank to use the clinic number from the Info strip. Include the country code. Used by the department page later."), **Department page (coming later)** (sub descriptions with a large textarea and the help text "Not shown on the website yet. Separate paragraphs with a blank line."), Visibility. Delete for superusers only; bulk delete removed (as in the other admins).
- Cache: raw rows `departments_raw:<lang>` for 3600 s; the effective WhatsApp number is resolved at render time (the default can change). `post_save`/`post_delete` on `Department` and `InfoSlot` (default number) clear both language keys (extend the existing receiver). Cold cache: 1 query for the departments plus the existing shared default-number read.
- `get_departments_section(lang, ui)` returns `{eyebrow, heading, subtitle, cards, count, position_template}` or `None` (no active department or `DatabaseError`); the section is omitted when `None`. Card dicts include `slug`, `name`, `description`, `icon`, `accent`, `url` (the details page, see below), `sub_paragraphs` (not rendered).
- Seed `0016_seed_departments`: Urgent care & observation, Pharmacy & opticals, Laboratory & checkups (main descriptions from the reference: "Walk-in assessment for urgent concerns and observation services." / "Medication and optical services during the same visit." / "In-house lab testing and health checkup packages."), then General Medicine, Pediatrics, Dentistry, Dermatology, Obstetrics and Gynecology with short drafted main descriptions. Arabic filled and flagged "needs native review". Sub descriptions blank. The old "Laboratory and Radiology" entry is replaced by "Laboratory & checkups". No "TODO" text and no "Makkah" place text in the seed. (Q4 for review/inactive option.)

### Future department page contract (not built)

`DEPARTMENT_PAGES_ENABLED = True` in `departments.py` (with a TODO, same style as `PACKAGES_PAGE_ENABLED` in `packages.py`): the card's "More details" link points to `/departments/<slug>/` (AR `/ar/departments/<slug>/`) and leads to a 404 until the page is built; set it to `False` to hide the link on every card. The page itself (later): H1 = name; main description = intro; `sub_paragraphs` = body; its own hard-coded Enquire/WhatsApp text and button using the department's `whatsapp` number (the message is not stored in the `Department` model); unique title/meta per language, canonical, hreflang pair, sitemap entries (only when the page exists). No model change needed then.

## 6. HTML outline

```html
<section id="services" class="dp-section" aria-labelledby="services-title">
  <div class="container">
    <p class="dp-eyebrow">{{ section.eyebrow }}</p>
    <h2 id="services-title" class="dp-title">{{ section.heading }}</h2>
    <p class="dp-sub">{{ section.subtitle }}</p>
    <div class="dp-slider" data-slider data-mode="slider" data-autoplay="0">
      <button class="dp-arrow dp-prev" type="button" aria-label="..." aria-controls="dp-track">...</button>
      <ul id="dp-track" class="dp-track" role="region" aria-label="..." tabindex="0">
        <li class="dp-card dp-accent-green" data-department="{{ c.slug }}">
          <span class="dp-icon" aria-hidden="true">{% include "partials/dp_icon.html" %}</span>
          <h3 class="dp-card-title">{{ c.name }}</h3>
          <p class="dp-card-text">{{ c.description }}</p>
          <a class="dp-more" href="{{ c.url }}" aria-label="{{ c.more_aria }}">{{ ui.dp_more }} ...</a>
        </li>
      </ul>
      <button class="dp-arrow dp-next" ...>...</button>
    </div>
    <p id="dp-status" class="visually-hidden" aria-live="polite"></p>
    <button class="dp-viewall" type="button" aria-expanded="false" aria-controls="dp-track" data-more="..." data-less="...">...</button>
  </div>
</section>
```

All cards are in the initial HTML (crawlable). The section keeps `id="services"` and `aria-labelledby="services-title"`; the sub description is not in the HTML.

## 7. SEO, accessibility, performance

- Server-rendered text in both languages; clinic name and **Riyadh** in the subtitle; department names as `h3`; no text in images.
- Icon tile decorative; colour never carries meaning alone. The "More details" link uses `#0b7f70` or darker for >= 4.5:1 on white; verify in the browser.
- Visible focus (2px accent outline) on arrows, links, View all and the track; tap targets >= 44px.
- No image requests; CSS about 6 KB; shared slider script is cached when the packages section also loads it.
- `MedicalClinic` `availableService` structured data: out of scope (Q5).

## 8. Responsive table

| Width | Visible cards | Arrows | Notes |
|---|---|---|---|
| >= 1200 | 3 | shown, overlap edges | H2 about 3.6rem |
| 768-1199 | 2 | shown | |
| 576-767 | 1.15 | shown | |
| < 576 | 1.15 | hidden | H2 about 2.2rem; swipe |
| Grid (View all) | 3 / 2 / 1 | hidden | all cards, full text |

## 9. Acceptance criteria

1. The section shows eyebrow, H2 "Our Medical Services", subtitle and cards matching the reference, in EN (`/`) and AR (`/ar/`, mirrored, Arabic copy).
2. Each card shows only icon, department name, main description and a "More details" link to `/departments/<slug>/` (AR `/ar/departments/<slug>/`); there is no Enquire/WhatsApp button on the card. With `DEPARTMENT_PAGES_ENABLED = False` the link is hidden on every card.
3. The sub description and the image (with its alt text) are saved and editable in the admin and available through `sub_paragraphs` and `image_urls()`, and appear nowhere on the page; the home page makes no image request for departments.
4. Arrows glide one card per click, are disabled at the ends; swipe and keyboard work; live region announces position (Arabic digits in AR).
5. View all shows a 3/2/1 column grid with every card; Show less returns; the button is hidden when everything fits.
6. Admin: add, reorder, hide, translate; changes appear after save (cache cleared); an active department without Arabic name or main description is rejected; slug is unique and does not change when the name is edited.
7. Each department can have its own WhatsApp number (validated and normalised; blank falls back to the clinic default); the card shows no WhatsApp button and no number; the model has no message or show-enquire fields; slugs are unique and stable.
8. No horizontal overflow at 375, 800 and 1400 px in both languages; Arabic text not clipped.
9. No place-name "Makkah" anywhere in the rendered page, JSON-LD, map or FAQ; the clinic name is unchanged.
10. `py manage.py check` clean; tests cover builder (order, active filter, AR rules, details link building and the `DEPARTMENT_PAGES_ENABLED` switch, accent by position, `sub_paragraphs`, image validation and variants, alt-text rule, file cleanup on replace/delete), cache invalidation, admin validation, slug stability, markup (all cards in HTML, `h3` per department, no sub description in HTML), removal of `site.services`, and the Riyadh location data.

## 10. Location fix: Makkah to Riyadh (applies to the same change)

- `views.SITE`: `city` Riyadh, `region` Riyadh Province, `geo` Riyadh centre as a placeholder (24.7136, 46.6753) until the exact address/map link is supplied; `map_embed_url` and `directions_url` built from the same coordinates; `gbp_url` stays TODO.
- `views.PAGE` and the Arabic equivalents: title "Polyclinic in Riyadh | Safa Makkah Polyclinic 2", description and H1 with Riyadh (Arabic: الرياض); FAQ "Where is the clinic located in Riyadh?"; opening-hours FAQ text keeps the clinic name.
- `templates/index.html` (2 hits), `management/commands/seed_carousel.py` (9 hits), `tests.py` (3 hits), docs under `.claude/docs/**`: replace place references with Riyadh; keep the clinic name and brand ("Safa Makkah", "صفا مكة").
- Existing database carousel rows are data: after the change, list any that still mention Makkah so they can be edited in the admin.
- JSON-LD (`addressLocality`, `areaServed`, `geo`) follows `SITE` automatically.

## 11. Out of scope

- The department detail pages themselves (only the data and the constant are prepared).
- Images or photos on cards, pricing, booking forms.
- Merging with "Choose your service" (Q1).

## 12. Open questions (defaults in bold)

1. Merge the "Choose your service" buttons into these cards later? **Keep both for now.**
2. Shared `slider.js` extracted from `packages.js` (**recommended**) or a copied script (no risk to packages, duplicated code)?
3. Autoplay on this section? **Off.**
4. Seed content: **three reference departments plus five more with drafted main descriptions, all active and flagged for review**, or the five as inactive until real text is supplied?
5. `availableService` structured data later? **Yes, separate task.**
6. Exact Riyadh address, phone map link and coordinates: **placeholders (Riyadh centre) until supplied.**

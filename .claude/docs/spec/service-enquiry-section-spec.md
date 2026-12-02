# Spec: "Choose your service" quick-enquiry section

Status: draft for implementation. Scope: spec only. App: `landingpage`. Reference design: `service.PNG` (9 items, rows of 4/4/1).

## 1. Goal
One rounded card directly after the info strip: heading, subtitle, "QUICK ENQUIRY" pill, and a grid of service buttons. A click opens WhatsApp (new tab) with a pre-filled enquiry for that service. Items, section texts and per-item numbers are managed in Django admin; no code or template change is needed to add, edit, reorder or hide a service.

## 2. Placement and files
| Item | Path / decision |
|---|---|
| Position | `index.html`: `{% include "partials/info_strip.html" %}` then `{% include "partials/section_service_enquiry.html" %}`, before the rest of the page content |
| Partial | `landingpage/templates/partials/section_service_enquiry.html` |
| CSS | `landingpage/static/css/service-enquiry.css`, linked from `base.html` only when the section renders (same pattern as Swiper assets); all colours, radii, spacing, shadows as CSS variables in a `:root` block at the top of this file |
| JS | none |
| Models, admin, migrations | `landingpage/models.py`, `admin.py`, `migrations/0003_*` (schema), `0004_*` (seed data) |
| Builder | `landingpage/serviceenquiry.py` (like `infostrip.py`): `get_service_section(lang, ui)` returns `{heading, subtitle, badge, items:[{label, href, hint}]}` or `None` |
| Template access | the view puts `service_section` in the context (same as `info_slots`); no template tag needed. Floating buttons later call `ClinicContact.get_solo().whatsapp_number` |
| Section-level UI strings | `UI` dict in `views.py` only for the screen-reader hint and fallback message templates; heading/subtitle/badge in the DB (see 4.2) |

Note: `ClinicContact` does **not** exist in the codebase today (existing models: `PageSeo`, `Slide`, `InfoSlot`; clinic phone/email live in the `SITE` dict in `views.py` and in `InfoSlot` rows). This spec introduces it (open question 3).

## 3. Visual design (from screenshot)
- Card: white, radius ~28px, soft shadow, centred, `max-width: 1240px`, internal padding ~30px; section vertical margin ~48px.
- Header row: left = H2 "Choose your service" (dark navy, bold, ~28px) and subtitle (muted navy, ~16px); right = pill "QUICK ENQUIRY" (mint `#e3f6f0` background, green `#0b8a6a` text, uppercase, letter-spacing .12em, ~12px bold, radius 999px).
- Grid: CSS grid, 4 columns desktop, gap ~10px; last row stays start-aligned (left in LTR, right in RTL, automatic). Button: min-height 56px, mint-tint background `#f1f8f7`, 1px border `#dbeae6`, radius 14px, bold dark label (start side), north-east arrow icon (end side, green, ~14px).
- CSS variables: `--se-card-bg, --se-card-radius, --se-card-shadow, --se-ink, --se-muted, --se-btn-bg, --se-btn-border, --se-btn-border-hover, --se-accent, --se-pill-bg, --se-gap, --se-btn-height, --se-transition: 180ms`.
- CSS logical properties only (`margin-inline`, `padding-inline`, `text-align: start`, `inset-inline-*`).

### Responsive table
| Breakpoint | Columns | Notes |
|---|---|---|
| < 576px | 1 | header stacks: heading/subtitle, then pill; buttons full width, height >= 52px |
| 576-991px | 2 | pill stays at top end |
| >= 992px | 4 | max-width 1240px |

Item count is unbounded; the grid wraps. Card height depends only on item count and text wrapping (labels may wrap to two lines; `min-height`, not fixed height; `overflow-wrap: anywhere`).

## 4. Data model

### 4.1 `ServiceEnquiryItem`
| Field | Type | Rules |
|---|---|---|
| `name_en` | CharField(80) | required |
| `name_ar` | CharField(80), blank | required when `is_active` (model `clean()`) |
| `whatsapp_number` | CharField(15), blank | normalised on save; blank = use default; see 6 |
| `message_en` | CharField(300), blank | blank = default template |
| `message_ar` | CharField(300), blank | blank = default template |
| `sort_order` | PositiveIntegerField, default 0 | `ordering = ['sort_order', 'id']` |
| `is_active` | BooleanField, default True | hide without deleting |
| `updated_at` | DateTimeField(auto_now) | |

Message validation: max 300 chars; `{service}` is the only supported placeholder (any other `{...}` rejected); no `http://` / `https://` URLs allowed; single line (control characters/newlines rejected).

Method `effective_whatsapp_number(default)` is the single place for the fallback (see 5).

### 4.2 Section texts and default number: `ClinicContact` singleton (new)
Decision: **one singleton `ClinicContact` holds the default WhatsApp number and the section texts**, instead of a separate `SectionSettings`.
- Why: staff already think of "clinic contact settings" as one place; there is one default number that the floating buttons will also read; only 3 extra strings per language; one cache signal to wire. A separate `SectionSettings` is justified only if more sections need their own editable text (open question 8).
- Fields: `whatsapp_number` (normalised, may be blank), `service_heading_en/ar`, `service_subtitle_en/ar`, `service_badge_en/ar` (defaults from the screenshot; blank falls back to the `UI` dict default).
- Singleton: fixed `pk=1`, `get_solo()` classmethod creating the row on first use, admin without add/delete. The seed migration creates the row with a blank `whatsapp_number`.
- The `SITE` phone/email dict and `InfoSlot` are untouched by this feature.

## 5. Contact resolution (server-side, one function)
`ServiceEnquiryItem.effective_whatsapp_number(default)` returns `self.whatsapp_number or default or None`. The builder calls it with `ClinicContact.get_solo().whatsapp_number`. Templates contain no fallback logic.

| Item number | Default number | Result |
|---|---|---|
| set | any | item's own number |
| blank | set | default number |
| blank | blank | item omitted; remaining items still render |
| all items omitted / none active | - | whole section omitted (`service_section = None`) |

Scope of "contact option" = a WhatsApp number per item. Phone call or email per item is out of scope (open question 2; default answer: no).

## 6. Number format
- Stored: digits with country code, no `+`, spaces, dashes or brackets (e.g. `966566331262`).
- Admin accepts `+966 56 633 1262`, `00966566331262`, `(966) 56-633-1262`. `normalize_whatsapp(value)` strips non-digits, drops a leading `00`, and converts a Saudi local `05xxxxxxxx` to `9665xxxxxxxx`.
- Validation after normalisation: 8-15 digits; must include a country code (reject numbers still starting with `0`); reject raw input containing letters or characters other than `+ space - ( )`.
- Same validator for `ClinicContact.whatsapp_number`.

## 7. WhatsApp link
`https://wa.me/<number>?text=<message>` built in the builder and rendered into `href`: works without JS and is visible in page source.
- Message: item `message_<lang>` if set, else default template from `UI[lang]['wa_message']`: EN `Hello, I would like to enquire about {service}.` / AR `مرحباً، أود الاستفسار عن {service}.`
- `{service}` is replaced with the item name in the active language using `str.replace('{service}', name)` (not `.format`, so braces in names cannot crash).
- Encoding: `urllib.parse.quote(message, safe='')` (UTF-8 percent-encoding; space becomes `%20`, `&` becomes `%26`). The query has a single parameter, so no raw `&` appears in the URL.
- Attributes: `target="_blank" rel="noopener noreferrer"`.
- Language follows the page (`/` English, `/ar/` Arabic) via the existing `lang` context value.

### Seed data (data migration `0004`; all `whatsapp_number` blank; Arabic marked "to be reviewed by a native speaker")
| Order | name_en | name_ar (proposed) |
|---|---|---|
| 1 | Doctor Consultation | استشارة طبيب |
| 2 | New Iqama | إقامة جديدة |
| 3 | Renew Iqama | تجديد الإقامة |
| 4 | Baladiya | البلدية |
| 5 | Fitness certificate | شهادة اللياقة الطبية |
| 6 | Family & children | الأسرة والأطفال |
| 7 | School teachers | معلمو المدارس |
| 8 | Outside Riyadh visa | تأشيرة خارج الرياض |
| 9 | Malaysian visa | تأشيرة ماليزيا |

Section text seed: heading `Choose your service` / `اختر خدمتك`; subtitle `Choose a service and start a WhatsApp enquiry in seconds.` / `اختر الخدمة وابدأ استفسارك عبر واتساب في ثوانٍ.`; badge `Quick enquiry` / `استفسار سريع` (English uppercased by CSS only).

### Sample generated URLs
Placeholders: default number `966566331262`, own number `966501234567`.
1. English item, default number: `https://wa.me/966566331262?text=Hello%2C%20I%20would%20like%20to%20enquire%20about%20Doctor%20Consultation.`
2. Arabic item, default number ("استشارة طبيب"): `https://wa.me/966566331262?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%D9%8B%D8%8C%20%D8%A3%D9%88%D8%AF%20%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%20%D8%B9%D9%86%20%D8%A7%D8%B3%D8%AA%D8%B4%D8%A7%D8%B1%D8%A9%20%D8%B7%D8%A8%D9%8A%D8%A8.`
3. Item with its own number and a special character ("Family & children"): `https://wa.me/966501234567?text=Hello%2C%20I%20would%20like%20to%20enquire%20about%20Family%20%26%20children.`

Encoding test: the decoded `text` parameter of URL 3 equals `Hello, I would like to enquire about Family & children.`; the raw URL contains `%26` and no literal `&` after `?text=`.

## 8. Admin
`ServiceEnquiryItemAdmin`:
- `list_display`: `name_en`, `name_ar`, `number_used` (the effective number, or a grey "Uses default (966...)" marker; red "No number - hidden on site" when neither exists), `is_active`, `sort_order`, `updated_at`.
- `list_editable`: `is_active`, `sort_order`. `search_fields`: `name_en`, `name_ar`. `list_filter`: `is_active`.
- Form: EN and AR fields side by side (`fields = (('name_en','name_ar'), ('message_en','message_ar'), ...)`); help text under the number: "Leave blank to use the clinic's default WhatsApp number"; under messages: "Optional. Use {service} for the service name."
- Warning (`messages.warning` on save, and on the changelist) when more than 12 items are active.
- Prefer deactivate over delete: bulk delete action removed; single delete only for superusers.
- Permissions: staff group "Clinic editors" gets add/change/view on `ServiceEnquiryItem` and change/view on `ClinicContact`; no delete.
- `ClinicContactAdmin`: no add/delete; edits the single row.

## 9. Rendering, cache, resilience
- The view calls `get_service_section(lang, UI[lang])`. Cache key `service_section:<lang>`, Django cache (default LocMemCache today; a shared backend such as Redis is recommended in production because LocMem is per-process, open question 6), timeout 3600 s.
- `ClinicContact.get_solo()` is cached under `clinic_contact`. Cold render: at most 1 items query + 1 singleton query; warm: 0.
- Invalidation: post_save/post_delete on `ServiceEnquiryItem` and `ClinicContact` delete both language keys and `clinic_contact`. Changing the default number therefore updates every item without its own number immediately.
- Failure: `DatabaseError` is logged and `None` returned; no usable items returns `None`; the template wraps the section in `{% if service_section %}`.

## 10. HTML outline
```html
<section id="service-enquiry" class="service-enquiry" aria-labelledby="service-enquiry-title"
         lang="{{ lang }}" dir="{{ dir }}">
  <div class="container">
    <div class="se-card">
      <div class="se-head">
        <div class="se-head-text">
          <h2 id="service-enquiry-title" class="se-title">{{ service_section.heading }}</h2>
          <p class="se-subtitle">{{ service_section.subtitle }}</p>
        </div>
        <span class="se-badge">{{ service_section.badge }}</span>
      </div>
      <ul class="se-grid" role="list">
        <li class="se-item">
          <a class="se-btn" href="https://wa.me/..." target="_blank" rel="noopener noreferrer"
             data-service="doctor-consultation">
            <span class="se-label">Doctor Consultation</span>
            <span class="visually-hidden"> - {{ ui.opens_whatsapp }}</span>
            <svg class="se-arrow" aria-hidden="true" focusable="false">...</svg>
          </a>
        </li>
      </ul>
    </div>
  </div>
</section>
```
Classes: `service-enquiry`, `se-card`, `se-head`, `se-head-text`, `se-title`, `se-subtitle`, `se-badge`, `se-grid`, `se-item`, `se-btn`, `se-label`, `se-arrow`. `data-service` (slug of the English name) is a styling/analytics hook only; no tracking is implemented. Bootstrap `.container` and `.visually-hidden` are reused.

## 11. Interaction and motion (CSS only, no JS)
- Hover and `:focus-visible`: `translateY(-2px)`, slightly stronger shadow, `border-color: var(--se-btn-border-hover)`; arrow nudges diagonally (`translate(2px, -2px)`; RTL mirrored via a `--se-dir` variable of 1 / -1 multiplied into the X offset). Transition 180 ms ease-out.
- `:active`: `translateY(0)`, reduced shadow (settles back down).
- Focus ring: `outline: 3px solid var(--se-accent); outline-offset: 2px`, plus the same movement as hover.
- The site-wide decision to ignore OS reduced-motion for the sliders does **not** apply here: under `@media (prefers-reduced-motion: reduce)` there is no `transform` and no arrow movement; only colour/border-colour changes.

## 12. Arabic / RTL
- Language comes from the existing `/` vs `/ar/` routes; `lang` and `dir` are on `<html>` and repeated on the section.
- Heading block and badge swap sides, grid flows right to left, label at the right and arrow at the left: from `dir="rtl"` plus logical properties. The arrow mirrors with `transform: scaleX(-1)` under `[dir="rtl"] .se-arrow` (north-east becomes north-west).
- `[lang="ar"] .se-badge, [lang="ar"] .se-btn { text-transform: none; letter-spacing: 0; }`.
- Stable layout across languages: heading/subtitle area has `min-block-size` for two lines; labels wrap safely.
- Digits in names are shown as typed.

## 13. SEO and accessibility
- All labels are server-rendered text; links are plain crawlable anchors.
- One H2 (the card heading); the page's hidden H1 precedes it; no skipped level.
- `<section id="service-enquiry" aria-labelledby=...>`; items in `ul > li > a`; arrow `aria-hidden`; visually hidden suffix "opens WhatsApp in a new tab" (EN/AR from `UI`).
- Contrast >= 4.5:1: label `#0d2a35` on `#f1f8f7`; accent `#0b8a6a` on white; pill text on mint (darken the green if needed). Verify during implementation.
- Tap target min height 52px (48px required).
- No CLS: no images, inline SVG with fixed size, server-rendered.
- Navbar link: optional "Enquire" item to `#service-enquiry` (open question 6). Local-SEO intro (visible line under the heading or the subtitle): "Book or enquire about doctor consultations, iqama and visa medical checks at Safa Makkah Polyclinic 2, Makkah - on WhatsApp in seconds." (Arabic to be reviewed.)
- Floating WhatsApp/phone buttons (out of scope): the WhatsApp button reads `ClinicContact.whatsapp_number` (`https://wa.me/<number>`), the phone button the existing `SITE` phone, via one helper `get_default_whatsapp()` so the number is stored once and shares the same cache invalidation.

## 14. Acceptance criteria
- [ ] Staff can add, edit, reorder (`sort_order`) and deactivate a service in admin; the change appears on the page after save with no code change.
- [ ] An item with its own number opens `wa.me/<that number>`; an item with none opens the default clinic number.
- [ ] Changing `ClinicContact.whatsapp_number` updates every item without its own number immediately.
- [ ] An item with no own number and no default is omitted; with no usable items the whole section is omitted and the page still returns 200.
- [ ] The message contains the service name in the active language; `&`, Arabic and other special characters encode correctly (test in section 7).
- [ ] Numbers are normalised on save; invalid numbers (letters, fewer than 8 or more than 15 digits, no country code) are rejected in admin.
- [ ] Unknown placeholders and over-long messages are rejected; Arabic name required for active items; warning above 12 active items.
- [ ] Hover/focus movement is a subtle 2px lift and arrow nudge, 150-200 ms, and is disabled (colour change only) under reduced motion.
- [ ] `/ar/` is fully mirrored (heading/badge sides, grid direction, arrow glyph); the badge is not uppercased.
- [ ] All item text and `wa.me` hrefs are in the initial HTML (no JS needed).
- [ ] Keyboard (tab order, visible focus) and screen-reader pass; CLS 0; Lighthouse accessibility >= 95 on `/` and `/ar/`.
- [ ] Cold render adds at most 2 queries, warm render 0.
- [ ] Automated tests: resolution table (3 rows), URL encoding, validation, cache invalidation on item and `ClinicContact` save, DB-error fallback.

## 15. Out of scope
WhatsApp Business API or chat bot, message or click tracking in the database, forms, floating action buttons (only the shared-number approach is specified), payments.

## 16. Open questions
1. What is the clinic's default WhatsApp number? (Placeholder `966566331262` is the existing clinic mobile; WhatsApp may be a different line.)
2. Should a per-item contact also allow a phone call or email channel? Default: no, WhatsApp only.
3. `ClinicContact` does not exist yet: create it new (this spec) and later move the `SITE` dict / info-strip phone and email onto it, or keep them separate?
4. Native review of the proposed Arabic names, section texts and default Arabic message.
5. Default message wording (formal vs short; include the clinic name?).
6. Add a navbar link to `#service-enquiry`? Which cache backend will production use (LocMem is per-process, so invalidation reaches only one worker)?
7. Track clicks (analytics event or DB counter)? Default: no.
8. Keep section texts in `ClinicContact` (this spec) or a separate `SectionSettings` if more sections will need editable text?
9. Is the 12-active-items warning threshold right, and should there be a hard cap?
10. Arabic names use "و" instead of "&" (e.g. الأسرة والأطفال): confirm.


## Update (decision after review)
`ClinicContact` was **removed** (migration `0005_remove_clinic_contact`). The default WhatsApp number is now the first number of the Info strip **Phone** slot (`InfoSlot` key `phone`), read by `default_whatsapp()` in `landingpage/serviceenquiry.py` and normalised to digits with country code. A per-item `whatsapp_number` still overrides it. Section heading, subtitle and badge are fixed in the `UI` dict (no longer editable in admin). Saving an item or an info strip slot clears the section cache. Sections above that mention `ClinicContact` are superseded by this note.

**Later change:** the Info strip now has its own **WhatsApp** slot (`InfoSlot` key `whatsapp`, migration `0006`). `default_whatsapp()` uses it first (even when the slot is disabled in the strip) and falls back to the Phone slot.

**Later change:** the hover lift now also plays when the OS asks for reduced motion (site-wide decision; Windows "animations off" was hiding it). Section 11 reduced-motion rule is superseded.

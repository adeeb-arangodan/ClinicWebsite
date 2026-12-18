# Contact section ("Get in touch" + "Find us"): implementation plan

Status: plan, nothing implemented. Spec: `.claude/docs/spec/contact-section-spec.md` (read it first; it follows `Capture.PNG`: mint form panel on one side, "Find us" column on the other). One piece of work, one commit. **Blocked on one owner answer (spec Q1): the real phone numbers, WhatsApp, email, hours and street address.** The code does not depend on the answer (it reads the database), but nothing should be published with the current mismatching values.

## 0. Findings that shape the design

1. `partials/section_contact.html` is plain Bootstrap and reads the hard-coded `SITE` dict in `views.py`: `street`, `phone`, `phone_href`, `hours`, `gbp_url`, `directions_url`, `map_embed_url` (an iframe), `city`, `country`. `index.html` includes it after the FAQ. The navbar and the "Book" button link to `#contact` (keep `id="contact"`).
2. The same facts already exist in the database as **Info strip slots** (`InfoSlot`: `hours`, `location`, `phone`, `whatsapp`, `email`; bilingual `value`/`value_ar`; admin-editable). `infostrip.get_info_slots(lang, ui)` returns enabled slots as `{key, icon, heading, parts: [{text, href, ltr}]}` with phone numbers already split, `tel:` links built and Arabic digits applied. **Reuse it for the rows**: staff type each fact once. `serviceenquiry.default_whatsapp()` gives the clinic WhatsApp number (the WhatsApp slot, else the first phone) as digits; `ServiceEnquiryItem.effective_whatsapp_number(default)` gives a service's own number; `build_wa_link(number, message)` builds the `wa.me` link.
3. `SITE` is also read by the **footer** (`street`, `phone`, `phone_href`, `gbp_url`, `hours`) and by `_build_jsonld` (`telephone`, `address`, `geo`, `openingHoursSpecification`, `sameAs`). Today the three sources disagree (spec section 0). Decision for this commit: phone, street address, coordinates and the maps link move to the database (info strip phone + new `ContactSettings`) for the contact section, the footer and the JSON-LD, with a fallback to the `SITE` value when the database value is blank. **Opening hours in the JSON-LD stay on `SITE['hours']`** (structured days/times cannot be derived from the free-text slot); the footer hours switch to the Info strip hours text. This is flagged as a follow-up (spec Q2): the JSON-LD hours must be confirmed or dropped once the owner answers.
4. Existing helpers to reuse, not rewrite: `ARABIC_DIGITS`/`tel_href`/`PHONE_SPLIT` (`infostrip.py`), `normalize_whatsapp` (`whatsapp.py`), `validate_google_url` (`models.py`, added for the reviews), the singleton pattern of `DoctorsSettings` (`pk=1`, `get_solo()`, add-only-when-empty admin), the cache pattern of the other builders, `riyadh_today()` (`packages.py`).
5. The form needs **no server endpoint**: all behaviour is client-side (`contact.js`). The page therefore sets no CSRF token and the `<form>` has no `action`; the submit event is prevented.
6. The reference uses a static map **card** (link to Google Maps) instead of an iframe; the iframe and `site.map_embed_url` are dropped.

## A. Model (`models.py`, migration `00NN_contact_schema`, generated)

**`ContactSettings`** (single row): `area_en`, `area_ar` (80, required), `address_en`, `address_ar` (300, required), `maps_url` (URLField 500, blank, `validate_google_url`), `directions_url` (URLField 500, blank, `validate_google_url`), `latitude`, `longitude` (DecimalField 9,6, null/blank), `email_to` (EmailField, blank), `updated_at`. `verbose_name = 'contact settings'`; `get_solo()`; `save()` forces `pk=1`; `clean()`: coordinates both set or both blank and within range (-90..90, -180..180); area and address required (admin form level, so the seed row is complete).

Constant `CONTACT_CACHE_KEYS = [f'contact_raw:{lang}' ...]`; one `post_save`/`post_delete` receiver on `ContactSettings`, `InfoSlot` and `ServiceEnquiryItem` clears it (extend, do not duplicate, the existing receivers' pattern).

**Data migration `00NN+1_seed_contact_settings`** (idempotent `get_or_create(pk=1)`): area "Batha, Riyadh" / "البطحاء، الرياض"; address "Near Batha Metro Station, opposite Bangladeshi Market, Batha, Riyadh, Saudi Arabia." and an Arabic draft (flagged for native review); `maps_url` and `directions_url` blank; coordinates blank. Placeholder coordinates from `SITE['geo']` are NOT copied (they are only the centre of Riyadh), so the directions button stays hidden until the owner supplies a maps or directions link.

## B. Builder `landingpage/contact.py` (new)

- `format_intl(digits, lang)`: `966XXXXXXXXX` becomes `+966 XX XXX XXXX` (grouping 3-2-3-4), anything else `+` + digits; Arabic digits for `ar`.
- `_raw(lang, ui)` (cached): from `ContactSettings.get_solo()` the area/address (language fallback to English), `maps_url`, `directions_url` (else built from coordinates, else `None`), `email_to`; from `get_info_slots(lang, ui)` the rows `phone`, `email`, `hours`, `location` (parts reused as-is); from `default_whatsapp()` the WhatsApp row (`{text: format_intl(number), href: https://wa.me/number}`) when a number exists; `services`: active `ServiceEnquiryItem` as `{name (language), number (effective_whatsapp_number), id}` plus the "Other" option from `ui['ct_other']` (number = default); `wa_default`, `mail_to` (`email_to` or the email slot value).
- `get_contact_section(lang, ui)` returns that data plus `heading` (`ui['ct_find_heading'].format(area=area)`), `today` (Riyadh date as ISO, computed per request, not cached), and flags `has_form` (a WhatsApp number or an email exists). Never returns `None`: on `DatabaseError` it logs and returns a minimal dict (heading from `ui`, rows from `SITE` fallbacks) so the Book button target still exists.
- `nap(lang)` for the footer and JSON-LD: `{phone_display, phone_href, street, city_line, geo, maps_url}` from the same data with `SITE` fallbacks; used by `_build_jsonld(...)` and the footer template through a context variable `contact_nap`.

## C. Strings and view

- `UI['en']` and `UI['ar']` in `views.py`: all `ct_*` keys of spec section 2, plus `ct_find_heading` ("Right here in {area}." / "في قلب {area}."), and the message line labels `ct_line_name`, `ct_line_mobile`, `ct_line_about`, `ct_line_day`, `ct_line_time`, `ct_line_message`; the existing `ui.contact` / `ui.book` navbar keys stay.
- `index()`: `'contact_section': get_contact_section(lang, UI[lang])`, `'contact_nap': nap(lang)`; `_build_jsonld` uses `contact_nap` for `telephone`, `address.streetAddress`, `geo` (omitted when no coordinates) and `sameAs` (maps URL); hours still from `SITE`.
- `SITE`: remove `street`, `phone`, `phone_href`, `geo`, `gbp_url`, `map_embed_url`, `directions_url`, `email` after all readers are switched (grep first); keep `hours` (JSON-LD) with a TODO comment referencing spec Q2.

## D. Templates and static

- Rewrite `partials/section_contact.html`: `<section id="contact" class="ct-section" aria-label="{{ ui.contact }}" lang dir>` with `.container.ct-container > .ct-grid`:
  - **Form column**: `<form class="ct-panel" aria-labelledby="ct-form-title" novalidate data-contact data-lang="{{ lang }}" data-wa-default="{{ s.wa_default }}" data-mail-to="{{ s.mail_to }}">`; eyebrow, `<h2 id="ct-form-title" class="ct-form-title">`; fields with `<label for>` and inline error `<p class="ct-error" id="ct-err-name" hidden>` etc.; `<select id="ct-about">` whose `<option>`s carry `data-number`; `<input type="date" min="{{ s.today }}">`, `<input type="time">`; textarea `maxlength="300"`; the two buttons as `<a class="ct-btn ct-btn-wa" href="https://wa.me/<number>" data-wa target="_blank" rel="noopener noreferrer">` and `<a class="ct-btn ct-btn-mail" href="mailto:<to>" data-mail>` (real links so they work without JS); the note; a visually hidden `aria-live="polite"` status region. A `<noscript>` is unnecessary because the links degrade by themselves.
  - **Find us column**: `<div class="ct-info">` with eyebrow, `<h2 id="contact-title" class="ct-title">`, address `<p>` (`<address>` element), the contact rows `<ul class="ct-rows">` (icon partial + label + value; phone parts and email as `<bdi dir="ltr">` links, rows skipped when absent), the map card `<a class="ct-map" href maps_url target="_blank" rel="noopener noreferrer">` (only when `maps_url`; otherwise a non-link card) and the directions pill `<a class="ct-directions">` (only when a directions URL exists).
- `partials/ct_icon.html`: inline SVG icons (phone, whatsapp, mail, clock, crosshair, external arrow) with `aria-hidden`, `focusable="false"`.
- `static/css/contact.css` (prefix `ct-`; variables on `.ct-section` per spec section 6): grid `1fr` then at 992 px `minmax(0, 5fr) minmax(0, 6fr)` with gap 56 px (direction mirrors in RTL); panel radius 28 px; field grid (name/mobile and day/time two columns from 576 px); inputs radius 14 px, min height 48 px, accent focus outline, `.is-invalid` state; gradient WhatsApp button (check white-on-gradient contrast, darken the light stop if under 4.5:1), outline email button, hover lift; rows with 20 px icons; map card gradient with a faint grid made of two `repeating-linear-gradient`s; logical properties and `margin-inline-start` only (note the lesson from the FAQ icon: set physical margins before logical ones); no `prefers-reduced-motion` override (site decision).
- `static/js/contact.js` (no dependencies, strict mode, one IIFE finding `[data-contact]`): pure helpers `normalizeMobile`, `validate`, `formatDate` (`dd/mm/yyyy`, Latin digits), `formatTime` (`h:mm AM/PM`, `ص`/`م` in Arabic), `compose(lang, fields, labels)` (omits empty optional lines), `waLink(number, text)` (`encodeURIComponent`); the labels come from `data-*` attributes rendered from `UI` (no string literals in JS except the empty-case logic). Handlers: on each button click validate, show errors (`aria-invalid`, `aria-describedby`, focus the first invalid field, `preventDefault`), otherwise set the link's `href` and let the browser follow it (`target="_blank"` for WhatsApp; `mailto:` same tab). The selected option's `data-number` overrides the default number. Nothing is stored (no `localStorage`, no cookies, no network request).
- `base.html`: link `css/contact.css` and load `js/contact.js` (`defer`) when `contact_section`.

## E. Admin `landingpage/admin_contact.py` (new, imported at the end of `admin.py`)

`ContactSettingsAdmin`: add only when no row exists, no delete; fieldsets Address (area and address in both languages), Links (maps, directions, coordinates), Email (recipient); readonly `heading_preview` showing "Right here in {area}." in both languages (reads `UI`); fieldset description: "Phone, WhatsApp, email and opening hours are edited under Info strip." Update the help text of the `InfoSlot` admin fields to mention that these values also feed the Contact section.

## F. Tests (`tests.py`)

- `ContactModelTests`: singleton; required area/address; URL host validation; coordinates pair and range; `get_solo`.
- `ContactBuilderTests`: rows only from enabled, non-empty slots; WhatsApp row from `default_whatsapp()` and its formatting (`+966 56 633 1262`, Arabic digits); services list from active items plus "Other", per-service numbers; `directions_url` order of precedence (own, built from coordinates, none); heading from area (EN and AR); cache cleared by each of the three models; `DatabaseError` returns the minimal dict; `nap()` fallbacks to `SITE`.
- `ContactPageTests`: section on `/` and `/ar/` with both H2s; `id="contact"` once; no `<iframe` in the section; map card and directions links with `target="_blank"` and `rel="noopener noreferrer"`; hidden directions button without a link; form has no `action` and no `csrfmiddlewaretoken`; WhatsApp/email buttons are real links; select options include "Other" and `data-number`; the note text present; no "TODO"; old "Contact and Find Us" heading gone; footer shows the database phone and address; JSON-LD `telephone`/`address` come from the database, `geo` omitted without coordinates; JSON-LD `openingHoursSpecification` unchanged.
- `ContactAdminTests`: pages load; single-row rules; validation messages; preview.
- Existing tests that read `SITE` contact keys (footer, JSON-LD, info strip default number) are updated, not deleted; all must pass (207 now).

## Order of work

1. Model, migrations, model tests.
2. Builder (`contact.py`, `nap`), `UI` strings, view and JSON-LD wiring, builder tests; switch the footer; remove the unused `SITE` keys.
3. Templates, icons, CSS, JS, `base.html`; remove the iframe.
4. Admin and admin tests.
5. Verification below; one commit "Add contact section (enquiry form prepared for WhatsApp/email, find us)". Do not push unless asked.

## Verification

- `py manage.py check`, `py manage.py makemigrations --check`, `py manage.py test landingpage`.
- Headless Chrome (puppeteer-core, scratchpad), EN and AR at 1400, 800, 375: compare the 1400 px screenshot with `Capture.PNG`; submit with empty fields (both buttons blocked, first invalid field focused, errors announced); fill valid values and capture the URL the WhatsApp button opens by intercepting `window.open`/the anchor click, decode and compare the text with the expected message in English and Arabic; choose a service with its own number and check the target; the email button's `mailto:` URL; mobile formats `0551234567`, `+966 55 123 4567`, `966551234567` accepted and `12345` rejected; the date input rejects past dates (`min`); RTL mirrored; no horizontal overflow; no console errors; confirm no network request is made on submit.
- Rendered HTML checks: no iframe, no `action`, JSON-LD and footer NAP equal the contact rows.
- Grep: no `site.street`, `site.phone`, `site.gbp_url`, `map_embed_url`, "Contact and Find Us", or "TODO" left in the contact code or seeded data.
- Regression: info strip, service enquiry buttons, navbar scroll-spy, other sections.

## Risks and open points

- **Owner data (spec Q1)**: until the real phone, WhatsApp, email, hours and address are confirmed, the database values (info strip) are shown; the reference numbers must not be shipped. The WhatsApp info slot is currently disabled in the development database, so the WhatsApp row falls back to the first phone number.
- **Structured hours** in the JSON-LD stay on possibly wrong `SITE` values; this is a known inconsistency, left as a documented follow-up rather than guessed.
- Moving NAP to the database touches the footer, the JSON-LD and several tests; the `SITE` fallback keeps the page rendering if a value is blank.
- The `wa.me` text is encoded client-side; very long messages are limited by the 300-character message and the short field limits. Arabic text and emoji-free output are covered by tests in the browser.
- The form must never grow a server endpoint or analytics that captures field values (privacy note in the spec); a test asserts the absence of `action` and CSRF.
- Sticky/slide-up interactions: the panel uses the same `.container` slide-up as other sections; check it does not shift the layout when the date picker opens.
- Arabic strings and the Arabic address are drafts needing native review.

## As built (notes)

- `ContactSettings` (migration `0023`, seed `0024` with the Batha address and blank map links), builder `landingpage/contact.py` (`format_intl`, `get_contact_section`, `nap`), `section_contact.html`, `ct_icon.html`, `static/css/contact.css`, `static/js/contact.js`, admin `admin_contact.py`. The iframe and `SITE` keys `street`, `phone`, `phone_href`, `email`, `geo`, `gbp_url`, `map_embed_url`, `directions_url` are removed; the footer and the JSON-LD (`telephone`, `address.streetAddress`, `geo`, `sameAs`) now read the database through `nap()`. JSON-LD opening hours still come from `SITE['hours']` (marked with a TODO; spec Q2).
- Phone, WhatsApp, email and hours come from the Info strip (`get_info_slots`, `default_whatsapp`). The WhatsApp number is used even if the WhatsApp slot is disabled (that is how `default_whatsapp()` already works for the service buttons); in the development database it falls back to the first phone number.
- `JSON-LD geo` is omitted until real coordinates are entered (the old placeholder Riyadh-centre coordinates are no longer published).
- The form posts nowhere (no `action`, no CSRF token); `contact.js` builds the `wa.me` or `mailto:` link on click. Checked in headless Chrome: empty submit blocked with errors and focus on the first field; the decoded WhatsApp message in English and Arabic (empty optional lines omitted, `dd/mm/yyyy`, `5:30 PM` / `5:30 م`); the selected service's number is used; the date input's `min` is today (Riyadh); a bad mobile is blocked; clicking makes no network request.
- Buttons use `flex: 1 1 auto` with `white-space: nowrap` (a fixed 200 px basis wrapped "Continue to WhatsApp" onto two lines).
- Tests: 227 pass (20 new). Not done: the real phone, WhatsApp, email, hours and street address from the owner (spec Q1); map and directions links.

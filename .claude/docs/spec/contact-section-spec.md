# Contact section ("Get in touch" + "Find us"): spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (Desktop). Two columns.

- **Left**: a pale mint rounded panel with the eyebrow "GET IN TOUCH", the heading "Request an appointment or enquiry.", and a form: *Your name*, *Mobile number*, *I am enquiring about* (a select, first option "Doctor appointment"), *Preferred day (optional)* (date), *Preferred time (optional)* (time), *Message (optional)*. Two buttons: a green gradient **"Continue to WhatsApp ↗"** and an outline **"Continue by Email ↗"**. Small grey note: "This form prepares a WhatsApp message; it does not confirm an appointment. Please do not enter symptoms, medical records or other sensitive health information."
- **Right**: eyebrow "FIND US", very large navy H2 "Right here in Batha, Riyadh.", the address ("Near Batha Metro Station, opposite Bangladeshi Market, Batha, Riyadh, Saudi Arabia."), four contact rows with icons (Call our clinic, WhatsApp, Email, Opening hours), a pale gradient **map card** ("Batha, Riyadh", "View the clinic area on Google Maps") and an outline pill **"Get directions ↗"**.

**Replaces the current Contact section** (`partials/section_contact.html`: heading "Contact and Find Us in Riyadh", address, phone, hours list, two Bootstrap buttons and an embedded Google map iframe, all from the hard-coded `SITE` data).

## 0. Findings and decisions

| Item | Decision |
|---|---|
| **The reference data differs from the site's data** | Three versions of the same facts exist today. Reference: phones 011 404 0188 · 056 998 6270, WhatsApp +966 56 184 1555, email info@newsafamakkah.com, hours "Every day 6:00 AM – 11:00 PM". Info strip (database): phone +966 56 633 1262, WhatsApp slot disabled, email info@safamakkah.com, hours "07:00 - 00:00, every day", location "Near Batha Metro Station & Bangladeshi Market - Batha, Riyadh". `SITE` in `views.py`: phone +966 56 633 1262, email info@example.com, hours Saturday-Thursday 9 AM-11 PM and Friday 4-11 PM (also used for the JSON-LD opening hours). **The owner must confirm the real values (Q1) before launch**; the reference numbers are treated as design placeholders, not as data to copy. |
| One source of truth | The section shows phone, WhatsApp, email, hours and the short location text from the **Info strip slots** (`InfoSlot`, already editable in the admin in English and Arabic), so staff type each fact once. What the slots lack (headline area name, full address, map link, directions link, coordinates) goes into a new single-row model **`ContactSettings`** (section 3). `SITE` loses its phone, street, hours, geo, `gbp_url`, `map_embed_url`, `directions_url` (see Q2 for the footer and JSON-LD). |
| Form does not store anything | The form only **prepares a WhatsApp message or an email in the visitor's own app**, exactly as the note says. No database table, no server endpoint, no cookies, no analytics of the typed content. It never confirms an appointment. |
| Map | The reference uses a **static card that links to Google Maps** instead of an embedded map. Adopt it: no third-party iframe, no tracking, faster page. Q3 asks whether to keep the embed. |
| "Enquiring about" list | Reuse the existing `ServiceEnquiryItem` rows (Doctor Consultation, New Iqama, Renew Iqama, Baladiya, ...) so the list is edited in one place; each row's own WhatsApp number (if set) is used when that service is chosen, else the clinic default (`effective_whatsapp_number`, `default_whatsapp()`). A final "Other" option is added. |
| Headings | Two `H2`s: the right-hand "Right here in Batha, Riyadh." (the SEO heading with neighbourhood and city) and the left "Request an appointment or enquiry." Each block is its own landmark (`form` with `aria-labelledby`; the info block labelled by its heading); the section itself is `aria-label="Contact"`. |
| Section id and position | Keep `id="contact"` (navbar and footer links), after the FAQ. |
| Language | `UI['en'|'ar']` for all labels and the message templates; address, area name and map text are bilingual fields. The WhatsApp/email text is composed in the page language. |
| Location wording | Riyadh (neighbourhood Batha per the reference). "Safa Makkah" is only the clinic name. |

## 1. Placement and wiring

- App `landingpage`. Model `ContactSettings` in `models.py` (single row, `get_solo()` like `DoctorsSettings`); admin `admin_contact.py` imported at the end of `admin.py`; builder `landingpage/contact.py` with `get_contact_section(lang, ui)`; migrations `00NN_contact_schema` (generated) and `00NN+1_seed_contact_settings` (data: the single row with the Batha address from the reference).
- Templates: replace `partials/section_contact.html` (same include in `index.html`); icons inline SVG in `partials/ct_icon.html`. Static: `static/css/contact.css` (prefix `ct-`), `static/js/contact.js` (form handling, no dependencies). Both linked from `base.html` only when the section exists.
- Reuse: `infostrip` helpers (`PHONE_SPLIT`, `tel_href`, `arabic_digits`) for the phone rows, `serviceenquiry.default_whatsapp()` / `build_wa_link()` / `ServiceEnquiryItem.effective_whatsapp_number()`, `whatsapp.normalize_whatsapp`, the singleton admin pattern of `DoctorsSettings`.
- Cache: the builder caches the language-independent parts like the other sections (`contact_raw:<lang>`, 3600 s); receivers on `ContactSettings`, `InfoSlot` and `ServiceEnquiryItem` clear it.
- Keep a `.container` child so the site-wide slide-up (`site.js`) still applies.

## 2. Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) |
|---|---|---|
| ct_form_eyebrow | Get in touch | تواصل معنا |
| ct_form_heading | Request an appointment or enquiry. | اطلب موعداً أو استفساراً. |
| ct_name / ct_name_ph | Your name / Full name | الاسم / الاسم الكامل |
| ct_mobile / ct_mobile_ph | Mobile number / 05XX XXX XXX | رقم الجوال / 05XX XXX XXX |
| ct_about | I am enquiring about | استفساري عن |
| ct_other | Other | أخرى |
| ct_day / ct_time | Preferred day (optional) / Preferred time (optional) | اليوم المفضل (اختياري) / الوقت المفضل (اختياري) |
| ct_message / ct_message_ph | Message (optional) / Please share only general appointment details. | الرسالة (اختياري) / يرجى كتابة تفاصيل عامة عن الموعد فقط. |
| ct_btn_wa | Continue to WhatsApp | المتابعة عبر واتساب |
| ct_btn_mail | Continue by Email | المتابعة عبر البريد الإلكتروني |
| ct_note | This form prepares a WhatsApp message; it does not confirm an appointment. Please do not enter symptoms, medical records or other sensitive health information. | يجهّز هذا النموذج رسالة واتساب ولا يؤكد الموعد. يرجى عدم كتابة الأعراض أو السجلات الطبية أو أي معلومات صحية حساسة. |
| ct_err_name / ct_err_mobile | Enter your name. / Enter a valid mobile number. | أدخل اسمك. / أدخل رقم جوال صحيحاً. |
| ct_find_eyebrow | Find us | موقعنا |
| ct_call / ct_whatsapp / ct_email / ct_hours | Call our clinic / WhatsApp / Email / Opening hours | اتصل بالعيادة / واتساب / البريد الإلكتروني / ساعات العمل |
| ct_map_cta | View the clinic area on Google Maps | عرض موقع العيادة على خرائط Google |
| ct_directions | Get directions | احصل على الاتجاهات |
| ct_new_tab | (opens in a new tab) | (يفتح في علامة تبويب جديدة) |
| ct_wa_intro | Hello, I would like to request an appointment or make an enquiry. | مرحباً، أود طلب موعد أو الاستفسار. |
| ct_wa_lines | Name / Mobile / Enquiry about / Preferred day / Preferred time / Message | الاسم / الجوال / الاستفسار عن / اليوم المفضل / الوقت المفضل / الرسالة |
| ct_mail_subject | Appointment or enquiry request | طلب موعد أو استفسار |

`ct_wa_lines` is stored as separate keys (`ct_line_name`, ...). Phone numbers, the address and the area name are never hard-coded in `UI`.

## 3. Data model

### ContactSettings (a single row, `pk=1`)

| Field | Type | Notes |
|---|---|---|
| area_en / area_ar | CharField(80) | The neighbourhood and city in the heading, e.g. "Batha, Riyadh" / "البطحاء، الرياض". The H2 is built from it: "Right here in {area}." / "في قلب {area}." Required. |
| address_en / address_ar | CharField(300) | The full address line shown under the heading. Required. |
| maps_url | URLField(500) | The Google Maps link behind the map card (blank hides the card's link, not the card). Must be https on a Google host (reuse `validate_google_url`). |
| directions_url | URLField(500), optional | The "Get directions" link; blank builds `https://www.google.com/maps/dir/?api=1&destination=<lat>,<lng>` from the coordinates, and if those are blank too the button is hidden. |
| latitude / longitude | DecimalField(9,6), optional | Used for the directions fallback and the JSON-LD `geo` (Q2). Both or neither. |
| email_to | EmailField, optional | Recipient of "Continue by Email"; blank uses the Info strip email slot. |
| updated_at | DateTime | Auto. |

Everything else (phone numbers, WhatsApp, email, opening hours, short location) comes from `InfoSlot`. The section shows a row only when its slot is enabled and has a value; the WhatsApp row uses `default_whatsapp()` (the WhatsApp slot or, if that is disabled or empty, the first phone number), shown formatted with the country code.

## 4. Admin

- `ContactSettings`: single-row admin (add only when no row exists, no delete), fieldsets Address (area, address in both languages), Links (maps, directions, coordinates), Email (recipient); a read-only preview of the H2 in both languages; a notice that phone, WhatsApp, email and hours are edited under **Info strip** (with the slot names), so there is one place per fact.
- The existing Info strip and Service enquiry admins are unchanged (their help text mentions the Contact section).

## 5. Form behaviour (`contact.js`)

- Native form with `novalidate`; the script validates, then builds the link; without JavaScript the two buttons are plain links to `https://wa.me/<number>` and `mailto:<email>` (no prefilled text), so the page degrades gracefully.
- **Name**: required, trimmed, 2 to 80 characters. **Mobile**: required; digits, spaces, `+`, `-` and brackets; accepted when it normalises to 8 to 15 digits (Saudi local `05XXXXXXXX` accepted; same rule as `normalize_whatsapp`, repeated in JS). **Enquiry about**: required select (the first item is selected by default). **Preferred day**: `type="date"`, `min` = today (Riyadh date computed at render, so past dates are not offered). **Preferred time**: `type="time"`. **Message**: optional, 300 characters with a live counter only near the limit.
- **Continue to WhatsApp**: on click, validate; if invalid, show the inline error under the field (`aria-invalid`, `aria-describedby`, error text from `UI`), focus the first invalid field, and do not open anything. If valid, open `https://wa.me/<number>?text=<encoded message>` in a new tab (`noopener`). The number is the chosen service's own WhatsApp number or the clinic default (kept in `data-number` on each `<option>`).
- **Message text** (page language; empty optional lines omitted), for example:
  ```
  Hello, I would like to request an appointment or make an enquiry.
  Name: Sara A.
  Mobile: 0551234567
  Enquiry about: Doctor appointment
  Preferred day: 24/12/2026
  Preferred time: 5:30 PM
  Message: ...
  ```
  Dates are written `dd/mm/yyyy` with Latin digits so they read the same in both apps; times as `h:mm AM/PM` (`ص`/`م` in Arabic).
- **Continue by Email**: same validation; opens `mailto:<recipient>?subject=<ct_mail_subject>&body=<same message>` in the same tab.
- The form never sends data to the website's server. The note under the buttons is always visible. No `localStorage`, no cookies.
- Fields use `autocomplete="name"` and `autocomplete="tel"`, a `type="tel"` mobile field with `inputmode="tel"`, and `maxlength`.

## 6. Visual design and layout

CSS variables on `.ct-section`:

```
--ct-bg: #ffffff;  --ct-ink: #0e3550;  --ct-muted: #4f6b73;  --ct-accent: #0b7f70;
--ct-panel: #f1f8f8;  --ct-field-border: rgba(14,53,80,.16);  --ct-radius: 28px;
--ct-grad: linear-gradient(135deg, #0b7f9a, #12a37f);   /* WhatsApp button */
```

- Section: padding about 6rem (3.5rem on phones), white background; two columns inside the 1240 px container at 992 px and wider (form column about 5/12, info column about 6/12, gap 56 px), stacked below with the **form first** (Q7).
- **Form panel** `.ct-panel`: background `--ct-panel`, radius 28 px, padding 24 to 32 px; eyebrow (accent dash + uppercase accent text, as the other sections), heading about 1.9 to 2.4 rem navy weight 700 (letter-spacing -0.02em; Arabic: normal spacing); grid of fields: name and mobile side by side, select full width, day and time side by side, textarea full width (4 rows); on phones everything is one column. Labels 0.9 rem weight 600 muted-navy; inputs: white, 1px `--ct-field-border`, radius 14 px, min height 48 px, placeholder muted; focus: 3 px accent outline; error state: red-brown border and a short message below.
- **Buttons**: two equal-width buttons in a row (stacked on phones): WhatsApp (gradient `--ct-grad`, white text, radius 14 px, soft coloured shadow, trailing "↗" icon) and Email (white, 1px border, navy text). Hover lift 2 px (always on; the site ignores OS reduced-motion). The note below: 0.8 rem muted.
- **Find us column**: eyebrow, H2 `clamp(2.2rem, 4.6vw, 3.6rem)` navy weight 700, letter-spacing -0.03em, line-height 1.15 (looser than other sections because it wraps to two lines, as in the reference); address paragraph muted 1.05 rem. Four **contact rows**: a 20 px icon (phone, WhatsApp, mail, clock; accent or navy) at the start, then the bold label and the value under it; phone numbers and the WhatsApp number and email are links (`tel:`, `wa.me`, `mailto:`) styled as text; rows spaced 18 px.
- **Map card**: radius 22 px, about 160 px tall, pale mint to pale blue gradient with a faint grid pattern, a crosshair/pin icon centred, the area name and "View the clinic area on Google Maps" below it; the whole card is a link (`target="_blank"`, `rel="noopener noreferrer"`, visually hidden `ct_new_tab`). Hover: slight lift and deeper gradient.
- **"Get directions ↗"** outline pill under the card: white, 1px border, radius 999 px, min height 48 px, weight 600 (hidden when no directions link can be made).
- RTL: logical properties only; the columns swap sides automatically (form panel on the right in Arabic); the external-link arrows and icons mirror; `dir="auto"` on the name, mobile and message inputs; phone numbers and the email address are `dir="ltr"` runs (`<bdi>`) inside Arabic text; Arabic digits for numbers shown as text come from the Info strip helpers.

## 7. Behaviour and empty states

- The section is always rendered (the contact information is essential); rows whose Info strip slot is disabled or empty are skipped. If there is no WhatsApp or phone number at all, the WhatsApp button is hidden and the email button remains; if neither exists the form panel is replaced by the contact details only.
- The "Enquiring about" select lists the active `ServiceEnquiryItem` names (page language) plus "Other"; if there are none, only "Other".
- A missing `ContactSettings` row (should not happen after the seed) falls back to the Info strip location text and hides the map card.
- A database error: the section shows the contact rows from the Info strip if possible, otherwise only the heading and a phone link; the error is logged.

## 8. SEO and accessibility

- The H2 contains the neighbourhood and city (local relevance); address text is real text. The visible address, phone and email must equal the values in the footer and the JSON-LD (NAP consistency; Q2).
- `tel:`, `wa.me` and `mailto:` links have visible text; external links open in a new tab with `noopener noreferrer` and a visually hidden "(opens in a new tab)".
- Every field has a visible `<label>` and the optional ones say so in the label; errors are announced (`aria-live="polite"` region plus `aria-invalid`); the button text says where it goes ("WhatsApp", "Email").
- Colour contrast at least 4.5:1 for text, 3:1 for field borders and the focus outline; the green gradient button keeps white text above 4.5:1 (darken the light stop if the check fails).
- Keyboard: logical tab order (form first, then details), no focus traps; the date and time inputs use the browser's native controls.
- The note about not entering health information stays visible next to the buttons (privacy by design; nothing is collected by the website).

## 9. Privacy and policy notes

- The website stores and processes none of the typed content; it is only placed in a message that the visitor sends from their own WhatsApp or email app. Keep it that way: no server endpoint, no logging of field values, no analytics events carrying them (the existing analytics must not capture the form fields).
- The note tells visitors not to type symptoms or medical records; the message placeholder says "general appointment details only".
- A privacy policy page is outside this spec (Q6).

## 10. Tests (when implemented)

- Model: single row (`pk=1`, `get_solo`), required area and address in both languages, URL host validation, coordinates both-or-neither, directions fallback.
- Builder: rows come from the enabled Info strip slots only; WhatsApp number falls back to the phone; Arabic digits and Arabic text; heading built from the area; cache cleared by `ContactSettings`, `InfoSlot` and `ServiceEnquiryItem` changes; database error handling; select options from active services plus "Other", each with its number in `data-number`.
- Page: section present on `/` and `/ar/` with the right headings; `id="contact"` once; no embedded map iframe; map card and directions links have `target="_blank"` and `rel="noopener noreferrer"`; old "Contact and Find Us" heading and `SITE` contact keys gone; no "TODO"; the note text present; the buttons degrade to `wa.me/<number>` and `mailto:` links; no form `action` and no CSRF endpoint (the form posts nowhere).
- JS logic is kept in small pure functions (validate mobile, compose message, format date and time) and unit-tested with Node (or checked in the headless browser): invalid name and mobile block the buttons; message omits empty optional lines; Arabic and English templates; encoded output.
- Admin: single-row rules, validation messages, preview.
- Browser (headless Chrome, EN/AR at 1400/800/375): compare the 1400 px screenshot with `Capture.PNG`; fill the form and capture the URL the WhatsApp button would open (intercept `window.open`); invalid state; RTL mirrored; no horizontal overflow; no console errors.

## 11. Acceptance criteria

1. The section matches the reference: the mint form panel on one side and the "Find us" column (H2, address, four contact rows, map card, directions pill) on the other, in English and mirrored in Arabic.
2. Filling the form and pressing "Continue to WhatsApp" opens WhatsApp with a readable prefilled message in the page language, sent to the right number; "Continue by Email" opens the mail app with the same text. Invalid or missing name and mobile block both buttons with clear inline errors.
3. Nothing typed is sent to or stored by the website.
4. Phone, WhatsApp, email, hours and short location come from the Info strip (typed once); area, address, map and directions come from the new Contact settings, all bilingual where text.
5. No embedded third-party map; the map card and "Get directions" open Google Maps in a new tab.
6. The values shown are the owner's confirmed real details (Q1); no placeholder or "TODO" text remains.
7. Existing tests pass; new tests cover section 10.

## 12. Open questions (defaults used if unanswered)

- **Q1** **Which details are correct?** The reference, the Info strip and `SITE` disagree on phones, WhatsApp, email and hours (section 0). Default: the Info strip values stay until the owner confirms; the reference values are not copied. Please confirm the real phone numbers, WhatsApp number, email, opening hours and street address.
- **Q2** Should the footer and the JSON-LD (`telephone`, `address`, `geo`, `openingHoursSpecification`) also read from the same source? Default: yes for phone, address and geo; the structured opening hours need a decision (today they say Saturday-Thursday 9-11 PM and Friday 4-11 PM, which contradicts the Info strip and the reference): either add structured hours to `ContactSettings` (days, opens, closes) or drop the JSON-LD hours until confirmed.
- **Q3** Keep an embedded Google map somewhere (for example under the card)? Default: no, the card replaces it.
- **Q4** Add a spam or consent control? Default: none needed (nothing is sent to the website).
- **Q5** Record enquiries on the server (a table or an email to staff)? Default: no, WhatsApp/email only, as the note promises.
- **Q6** Link a privacy policy page from the note? Default: not in this version.
- **Q7** On phones, form first or contact details first? Default: form first.
- **Q8** Send the preferred day as `dd/mm/yyyy` Latin digits? Default: yes.
- **Q9** Add a "Fax"/second email or social links to the contact rows? Default: no (the reference has four rows).

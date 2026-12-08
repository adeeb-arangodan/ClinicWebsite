# Insurance Information section: technical spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (dark teal band, glass card, provider strip, text block, WhatsApp button).

## 0. Corrections to the brief (what the code actually has)

| Brief says | Repo reality | Decision |
|---|---|---|
| Singleton `ClinicContact` holds the default WhatsApp number | `ClinicContact` was removed. The default number is `default_whatsapp()` in `landingpage/serviceenquiry.py` (Info strip WhatsApp slot, else first Phone slot) | Reuse `default_whatsapp()` and `build_wa_link(number, message)`. Do not duplicate. |
| Add an `InsuranceProvider` list | A placeholder `partials/section_insurance.html` already exists (static `site.insurers` list in `views.SITE`, a `<h3>` per insurer) | Replace the partial. Remove `site.insurers` from `SITE` once nothing else reads it (check the FAQ JSON-LD and tests). |
| Settings singleton "ClinicContact or SectionSettings" | Doctors use `DoctorsSettings` (`get_solo()`, EN/AR text fields) | New singleton `InsuranceSettings` with only `phone` and `whatsapp`; the section text is hard-coded in `UI` (section 3.2). |
| Section-specific WhatsApp number: "default no" | Requirement changed: the settings model holds only an optional phone and WhatsApp number (no text fields) | See 3.2 and 4. Blank = use the Info strip defaults. |
| Reduced-motion override: none for hover | Site-wide product decision: OS `prefers-reduced-motion` is ignored, animations always on | Follow it, including for the marquee (open question Q3 asks whether to make an exception). |

## 1. Placement and wiring

- App: `landingpage` (models, admin in `admin_insurance.py` imported at the end of `admin.py`, signals in `models.py`, migrations `0010_insurance_schema`, no seed of visible rows).
- Data access: `landingpage/insurance.py` with `get_insurance_section(lang, ui)` returning a dict or `None` (same shape of API as `get_doctors_section`). Called from `views.index()` and passed as `insurance_section`. A template tag is not needed.
- Template: `templates/partials/section_insurance.html` (rewritten; wrapped in `{% if insurance_section %}`), included from `index.html`.
- Static: `static/css/insurance.css`, `static/js/insurance.js` (about 1 KB). Both linked in `base.html` only when `insurance_section` exists, like `doctors.css`.
- Position: keep it after Our Medical Services and before Packages (the current order is Service enquiry, Doctors, Services, Insurance, Packages, About, Testimonials, FAQ, Contact). Reason: the band is a strong visual break, and insurance is the question patients ask after they know the services; it also keeps the Contact section last. (Q5.)
- Navbar: the `#insurance` link already exists; keep it. The band has `id="insurance"` on the `<section>`.
- Site-wide slide-up animation (`site.js`) targets `#main section[id] > .container`. The new section must keep a `.container` child so it animates like the others; the band background itself is not animated.

## 2. Visual design

CSS variables on `.insurance` (one place):

```
--ins-bg: linear-gradient(120deg, #0a2f4a 0%, #0d4a5c 55%, #12746f 100%);
--ins-card-bg: rgba(255,255,255,.08);  --ins-card-border: rgba(255,255,255,.18);
--ins-card-radius: 24px;  --ins-max: 1240px;
--ins-eyebrow: #8ff0d2;  --ins-text: #fff;  --ins-muted: rgba(255,255,255,.82);
--ins-tile-w: 96px;  --ins-tile-h: 150px;  --ins-tile-gap: 14px;
--ins-tile-radius: 14px;  --ins-badge: 44px;  --ins-logo-box: 36px;
--ins-speed: 35;            /* px per second */
--ins-btn-grad: linear-gradient(135deg,#0b7f9a,#0b8a6a);
--ins-transition: 180ms;  --ins-lift: 3px;
```

- Band: full width, vertical padding 64px (40px on mobile), diagonal gradient. Decorative plus shape at the upper end (`inset-inline-end: 6%`, about 56px, `rgba(255,255,255,.12)`), a `<span aria-hidden="true">` with CSS-drawn bars, no image.
- Card: centered, `max-width: var(--ins-max)`, glass fill + 1px light border + large radius, `backdrop-filter: blur(6px)` (optional, a solid fallback fill is already semi-transparent), padding 30px.
- Desktop grid (>= 992px): `grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr) auto`, `align-items: center`, gap 32px. Zone 1 strip, zone 2 text, zone 3 two stacked buttons (Enquire on WhatsApp on top, Call below), same width.
- Provider tile: fixed `--ins-tile-w` x `--ins-tile-h` (the screenshot's 78x135 is too tight for names; spec uses 96x150, adjustable via variables), white, radius `--ins-tile-radius`, soft shadow. Top: circular badge (`--ins-badge`, mint `#e3f6f0`) holding the logo in a fixed `--ins-logo-box` square, `object-fit: contain`. Below: name, centered, `font-size: .78rem`, weight 600, color `#27485a`, max 3 lines (`-webkit-line-clamp: 3`; full name stays in the DOM). All tiles identical size.
- No logo: inline shield SVG (`aria-hidden`, same one for every tile) inside the badge.
- Text block: eyebrow (`.75rem`, uppercase, letter-spacing `.14em`, color `--ins-eyebrow`, leading 18x2px dash via `::before`), H2 (`clamp(1.6rem, 2.6vw, 2.2rem)`, white, weight 700), paragraph (`--ins-muted`).
- Two buttons in `.ins-actions` (stacked on desktop, 8-12px gap; side by side on tablet; full width each on mobile). Both min height 52px, padding `0 26px`, radius 14px, bold label:
  - `.ins-btn` **Enquire on WhatsApp** (primary): gradient fill, 14px north-east arrow SVG (mirrored in RTL with `scaleX(var(--ins-flip))`).
  - `.ins-btn-call` **Call** (secondary): translucent white fill with a 1px light border, white text, phone icon; on hover it fills white with dark teal text. The number is not part of the label (it is in the `tel:` link and the `title`); optional visible number in `<bdi dir="ltr">` after the label is left to the design pass.
- Edge fade on the strip: yes, optional but included: `mask-image: linear-gradient(to right, transparent, #000 8%, #000 92%, transparent)`; symmetric, so it works unchanged in RTL.

### Responsive table

| Width | Card layout | Tile | Strip | Button |
|---|---|---|---|---|
| >= 992px | 3 columns: strip, text, button | 96x150 | marquee, width of column 1 | auto width, right column |
| 576-991px | 1 column: strip, text, button | 88x140 | full card width, marquee | centered, min 240px |
| < 576px | 1 column, padding 20px | 80x130 | full width, marquee | full width |

All breakpoints change only variables (`--ins-tile-w/h`) and the grid.

## 3. Data model

### 3.1 `InsuranceProvider`

| Field | Type | Notes |
|---|---|---|
| name_en | CharField(80) | required; shown under the logo |
| name_ar | CharField(80) | blank allowed, but `clean()` requires it when `is_active` |
| logo | ImageField(`upload_to='insurance/originals'`) | optional; original kept |
| logo_alt_en / logo_alt_ar | CharField(120), blank | default at render: `"<name> insurance logo"` / `"شعار تأمين <name>"` |
| sort_order | PositiveIntegerField(default=0) | ascending; ties by `id` |
| is_active | BooleanField(default=True) | hides without deleting |
| created_at / updated_at | DateTimeField | auto |

Image handling (same pattern as `Doctor.photo`, via `imaging.make_variants` if it can emit one width; otherwise a small helper):
- Allowed: PNG, JPEG, WebP. SVG not allowed (script risk; sanitising is out of scope, Q4).
- Max 200 KB; min 120x120 px; recommended 240x240 px or larger, square-ish, transparent PNG/WebP background.
- On save: generate `insurance/<slug>-120.webp` (2x of the 60px badge area, covers `--ins-logo-box` at 3x DPR) and a PNG/JPEG fallback of the same size; original untouched. `logo_urls()` returns `{webp, fallback, width, height}`.
- `help_text` on `logo`: "Use only logos you are authorized to display."

### 3.2 `InsuranceSettings` (singleton, `pk=1`, `get_solo()` like `DoctorsSettings`)

Holds **only** the two contact numbers. All section text (eyebrow, heading, paragraph, button labels, strip label, WhatsApp message) is hard-coded in the `UI` dictionary in `views.py` under new `insurance_*` keys, EN and AR, like the other fixed UI strings. Nothing textual is editable in admin and there are no text fields on this model.

| Field | Type | Meaning | When blank |
|---|---|---|---|
| phone | CharField(30), blank, null | Number the "Call" button dials (`tel:` link, see 5) | Uses the Info strip **Phone** slot (first usable number) |
| whatsapp | CharField(30), blank, null | Number the "Enquire on WhatsApp" button opens | Uses `default_whatsapp()` (Info strip **WhatsApp** slot, else its Phone slot) |

Both are optional and blank by default. Validation: both go through the existing `whatsapp.normalize_whatsapp` / `tel_href` rules (digits with country code; `+`, spaces and dashes accepted); an unusable value is a form error, not silently ignored.

Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker, Q8):

| Key | EN | AR |
|---|---|---|
| insurance_eyebrow | Insurance information | معلومات التأمين |
| insurance_heading | Planning to use your insurance? | هل تخطط لاستخدام تأمينك؟ |
| insurance_body | Contact us before your visit to confirm whether your insurance provider and the required service are covered. | تواصل معنا قبل زيارتك للتأكد مما إذا كانت شركة التأمين الخاصة بك والخدمة المطلوبة مشمولة. |
| insurance_whatsapp_btn | Enquire on WhatsApp | استفسر عبر واتساب |
| insurance_call_btn | Call | اتصل |
| insurance_strip_label | Accepted insurance providers | شركات التأمين المقبولة |
| insurance_pause / insurance_play | Pause moving list / Play moving list | إيقاف الحركة / تشغيل الحركة |
| insurance_wa_message | Hello, I would like to check whether my insurance provider and the required service are covered. | مرحبًا، أود التحقق مما إذا كانت شركة التأمين الخاصة بي والخدمة المطلوبة مشمولة. |

Admin (`admin_insurance.py`): `InsuranceProviderAdmin` (`list_display`: logo thumbnail, name_en, name_ar, is_active, sort_order; `list_editable`: is_active, sort_order; `search_fields`; `ordering`; fieldsets with EN and AR side by side; readonly logo preview on the form; warning via `messages.warning` when more than 24 active providers on save and on the changelist). `InsuranceSettingsAdmin` (no add if one exists, no delete). Permissions: add/change/delete for the staff group; delete of providers is allowed (deactivate is the recommended path).

## 4. Rendering, cache, fallbacks

- `get_insurance_section(lang, ui)`: one query for providers on a cold cache (the settings row is read with `get_solo()`; the numbers are resolved in the cold build: `whatsapp` or `default_whatsapp()`, and `phone` or the Info strip Phone slot (a new tiny helper `default_phone()` next to `default_whatsapp()`, sharing its slot parsing); all of this is part of the cold build, so the target is **1 query for the providers + the existing 2 shared reads**, the same budget statement as the doctors test; acceptance criterion says "1 query" for the providers). Result cached under `insurance_section:<lang>` for 3600 s in the default cache backend (local memory today; swap to Redis later with no code change).
- Invalidation: `post_save` / `post_delete` on `InsuranceProvider`, `InsuranceSettings`, and on `InfoSlot` (the number can change). Delete both language keys.
- Context returned: `eyebrow, heading, body, button, strip_label, wa_href, tel_href, call, providers[{name, logo{webp,fallback,w,h} | None, alt}], animate, copies, duration`.
- Fallbacks: no active providers -> render text block and button only, centered (`.ins-card--solo`, single column, text centered). No WhatsApp number after the fallback (no override and no Info strip number) -> omit the WhatsApp button; no mobile either -> omit the Call button; keep the rest (if both are missing the actions block is omitted). `DatabaseError` -> log, return `None`, section omitted (page still renders). Nothing to show at all (no providers and no number) is still rendered with text.

## 5. HTML outline

```html
<section id="insurance" class="insurance" aria-labelledby="insurance-title" lang="{{ lang }}" dir="{{ dir }}">
  <span class="ins-plus" aria-hidden="true"></span>
  <div class="container ins-container">
    <div class="ins-card [ins-card--solo]">
      <div class="ins-strip" data-animate="1|0" style="--ins-count:N; --ins-copies:K; --ins-duration:Ts">
        <ul class="ins-track" aria-label="{{ strip_label }}">
          <li class="ins-tile"> <span class="ins-badge"><picture><source type="image/webp" srcset=".."><img src=".." width height alt="{{ alt }}" loading="lazy"></picture> | <svg shield aria-hidden></span><span class="ins-name">{{ name }}</span></li> ...
          <!-- duplicate copies: <li class="ins-tile ins-dup" aria-hidden="true" inert> with alt="" -->
        </ul>
        <button type="button" class="ins-pause" aria-pressed="false" aria-label="Pause"> (shown only when data-animate=1; unhidden by JS)
      </div>
      <div class="ins-text">
        <p class="ins-eyebrow">..</p><h2 id="insurance-title" class="ins-title">..</h2><p class="ins-body">..</p>
      </div>
      <div class="ins-actions">
        <a class="ins-btn" href="{{ wa_href }}" target="_blank" rel="noopener noreferrer">label <svg arrow aria-hidden></a>
        <a class="ins-btn ins-btn-call" href="{{ tel_href }}"><svg phone aria-hidden> {{ call }}</a>  <!-- only when a mobile resolves; plain tel: link, no target -->
      </div>
    </div>
  </div>
</section>
```

Provider names are `<span>`s, not headings. One `<h2>` in the section.

## 6. Marquee behavior

Approach: **CSS-only transform loop**, one track, the original list followed by duplicate copies; keyframe translates by exactly one set's width. Justification: runs on the compositor, no JS loop, no layout cost, pauses via `animation-play-state`.

- Tile width is fixed, so one set's width is `count * (tile_w + gap)`. Track uses `display: flex; gap: var(--ins-tile-gap); width: max-content`; each copy is a `display: contents` group, or the keyframe moves by `calc(-1 * var(--ins-count) * (var(--ins-tile-w) + var(--ins-tile-gap)))`. This needs no measuring and no JS.
- Static vs animated threshold (computed server side from fixed tile sizes is not possible because the strip width depends on the viewport, so the decision is a tiny script step): `data-animate` defaults to `1` when `count >= 5` (a safe lower bound for the narrowest strip); `insurance.js` then compares one set's width to the strip width on load/resize and sets `data-animate="0"` (static, `justify-content: center`, duplicates hidden with `display:none`, pause button hidden) when the set fits. Without JS, `count >= 5` animates and `count < 5` is static.
- Repeat count so there is never a gap: the strip must be covered by at least two copies of the set at any time. Server sets `copies = max(2, ceil(2400 / set_width_at_minimum_tile))`, where 2400 px is the widest strip we support; with 96 px tiles + 14 px gap and 5 providers that gives 2 copies (set = 550 px, so the template instead uses `copies = ceil(2 * 1240 / set_px)` capped at 6). Keyframe distance stays one set, so loop remains seamless for any copy count.
- Duration formula (constant speed): `duration = (tile_w + gap) * count / speed`. With defaults (110 px per tile, 35 px/s) that is `count * 3.14` s, set inline as `--ins-duration`; the template computes `count * seconds_per_card` where `seconds_per_card = 3.1` (a Python constant next to the CSS variables, documented as `(tile_w + gap) / speed`).
- Pseudo-CSS:

```
.ins-track { display:flex; gap:var(--ins-tile-gap); width:max-content;
             animation: ins-scroll var(--ins-duration) linear infinite; will-change: transform; }
@keyframes ins-scroll { to { transform: translateX(calc(-1 * var(--ins-count) * (var(--ins-tile-w) + var(--ins-tile-gap)))); } }
.insurance[dir="rtl"] .ins-track { animation-direction: reverse; }   /* reversed, not duplicated */
.ins-strip:hover .ins-track, .ins-strip:focus-within .ins-track, .ins-strip.is-paused .ins-track { animation-play-state: paused; }
```

  In RTL the track is anchored to the inline start and the keyframe moves the opposite way (`translateX(+...)` via the reversed direction).
- Pause rules: hover, focus within, the Pause/Play button, and `document.hidden` (script toggles `.is-paused-hidden`; browsers already throttle, so this is belt and braces).
- Pause/Play button: icon button 48x48 at the strip's inline-end bottom corner, over the edge fade (`position:absolute; inset-block-end:6px; inset-inline-end:6px`), toggles `is-paused`, sets `aria-pressed` and swaps `aria-label` ("Pause moving list" / "Play moving list", Arabic "إيقاف الحركة" / "تشغيل الحركة"). Visible focus ring `3px solid #8ff0d2`. Hidden when not animating.
- Smoothness: animate `transform` only; `will-change: transform` on the track only (single layer). Fixed strip height (`--ins-tile-h` + padding) reserved by CSS so there is no CLS.
- Hover/focus on tiles: lift `translateY(calc(-1 * var(--ins-lift)))` and stronger shadow; button lifts 2px and the arrow nudges (mirrored in RTL). No `prefers-reduced-motion` rules for these.
- Duplicates: `aria-hidden="true"`, `inert`, `alt=""`, the same image URLs (no extra downloads), generated by the template loop `{% for copy in copies %}`.

## 7. Arabic / RTL

- `lang`/`dir` on the section from the page language; all strings from `UI[lang]` (hard-coded).
- Grid order flips automatically in `dir="rtl"` (strip on the right). Text start-aligned. Use logical properties throughout.
- Arrow mirrored with the same `--ins-flip` custom property used by the other sections.
- Arabic text: no uppercase, no letter-spacing (`.insurance[lang="ar"] .ins-eyebrow`).
- Proposed Arabic strings are listed in 3.2 and need native-speaker review (Q8).

## 8. SEO and accessibility

- Provider names and the section text are server-rendered; only the first (non-duplicate) set is exposed to assistive tech and crawlers.
- `<section>` with `aria-labelledby`, one `<h2>`, `<ul aria-label>`, meaningful alt text on logos, `alt=""` on placeholders and duplicates.
- Copy says "confirm coverage"; no provider is described as covered.
- Contrast: white (`#fff`) and `#8ff0d2` on `#0a2f4a` to `#12746f` are above 4.5:1. The muted paragraph is `rgba(255,255,255,.82)` over the glass card; measure it against the lightest gradient stop (`#12746f`) in the implementation and raise to `.9` if below 4.5:1.
- Tap targets >= 48px for the Pause button and the WhatsApp button, visible focus rings on both.
- No structured data.

## 9. Acceptance criteria

- [ ] Admin can add, edit, reorder, deactivate and delete a provider (with a logo) and the page reflects it within the cache timeout, or immediately because the signal clears the cache; no code change.
- [ ] Strip moves continuously, seamlessly, at about 35 px/s regardless of the number of cards (4 and 20 give the same speed); reverses in RTL.
- [ ] Strip pauses on hover and on focus within; the Pause/Play button works by keyboard and exposes `aria-pressed`.
- [ ] With few cards (set fits the strip) they are static and centered, no animation, no pause button.
- [ ] A provider without a logo shows the shield placeholder.
- [ ] Duplicates are `aria-hidden`/`inert` with empty alt; a text-only fetch of the page lists each provider once.
- [ ] The WhatsApp button opens `wa.me/<whatsapp>` when set, otherwise `wa.me/<Info strip default>`, with the message in the active language; with no number at all the button is hidden.
- [ ] The Call button uses `phone` when set, otherwise the Info strip Phone slot; hidden when neither exists. Changing an Info strip slot or either insurance field updates the page (cache cleared by signal).
- [ ] An invalid insurance number is rejected in admin with a clear message.
- [ ] With no active providers the text and button still render (centered).
- [ ] Arabic page is fully mirrored.
- [ ] CLS 0; Lighthouse accessibility >= 95; smooth on a mid-range phone.
- [ ] At most 1 provider query on a cold cache; 0 on a warm cache.
- [ ] Logo upload rejects SVG and files over 200 KB; `name_ar` is required for active providers; a warning appears above 24 active providers.
- [ ] Existing tests still pass; new tests cover the section builder, the cache invalidation, admin validation and the WhatsApp links.

## 10. Seed and sample data

- Migration creates the `InsuranceSettings` row (both numbers blank) and **no** active providers. For local development only, a management command or fixture may add inactive placeholders ("Insurer name pending"); they are never visible until activated.
- Sample links (number `966500000000`):
  - EN: `https://wa.me/966500000000?text=Hello%2C%20I%20would%20like%20to%20check%20whether%20my%20insurance%20provider%20and%20the%20required%20service%20are%20covered.`
  - AR: `https://wa.me/966500000000?text=%D9%85%D8%B1%D8%AD%D8%A8%D9%8B%D8%A7%D8%8C%20%D8%A3%D9%88%D8%AF%20%D8%A7%D9%84%D8%AA%D8%AD%D9%82%D9%82%20...` (encoded by `build_wa_link` from the Arabic message in 3.2).

## 11. Out of scope

Provider detail page, per-provider coverage rules or plans, online eligibility checks, claims, a REST API.

## 12. Open questions

1. Real provider names and logos (supplied by the clinic).
2. Who is authorized to supply the logos, and does the clinic hold the right to display each one?
3. Honor `prefers-reduced-motion` for the marquee? Recommendation: keep the site-wide decision (always on) because the strip has a visible Pause button and pauses on hover/focus; revisit if accessibility review requires it.
4. SVG logos? Recommendation: no; PNG/WebP only.
5. Section position: keep after Services and before Packages (recommended), or move next to Contact?
6. Default WhatsApp message wording (current text is a proposal).
7. Resolved: `phone` and `whatsapp` live on `InsuranceSettings`, blank = Info strip defaults, and the page shows two buttons, **Enquire on WhatsApp** and **Call**. Label wording changed from the screenshot's "Check on WhatsApp" to "Enquire on WhatsApp"; confirm.
8. Native-speaker review of the Arabic strings.
9. Remove the old static `site.insurers` list and the FAQ placeholder text about insurance once real data exists.

# Health Checkup Packages section: technical spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (eyebrow, big H2, subtitle, two cards visible: a dark navy active card and a white card, circular arrows on the edges, centered "View all" pill). The reference cards still say "Ask about package" and "confirm with clinic"; this spec replaces those with the richer card below.

## 0. Corrections to the brief (what the code actually has)

| Brief says | Repo reality | Decision |
|---|---|---|
| Singleton `ClinicContact` holds the default WhatsApp number | `ClinicContact` was removed. The default number is `default_whatsapp()` in `landingpage/serviceenquiry.py` (Info strip WhatsApp slot, else Phone slot) | Reuse `default_whatsapp()` and `build_wa_link(number, message)`. Do not duplicate. |
| Language mechanism "Django i18n or inline conditionals" | The site uses neither: `views.UI['en'|'ar']` dictionaries, passed to templates as `ui`, plus `*_en/_ar` model fields | Follow it. "Hard-coded" text lives in `UI` (one place, in `views.py`), not in the database. Templates only print `{{ ui.pk_* }}`. This keeps this section consistent with Doctors, Insurance and Service enquiry. |
| Per-package switch "in settings or ClinicContact" | No contact model; Doctors/Insurance use small settings singletons, constants for fixed behavior | Constant `PACKAGES_PAGE_ENABLED = False` in `landingpage/packages.py` (same style as `DETAIL_PAGES_ENABLED` in `doctors.py`). No admin model is needed. |
| Section id `#packages` | The existing placeholder already is `<section id="packages">`; the Info strip "Offer packages" slot links to `#packages` (`infostrip.py`); the navbar links to `#packages` | Keep the id. Replace `partials/section_packages.html` and remove `SITE['packages']` and its `site.packages` loop. |
| Eyebrow/H2 etc. in "templates" | See row 2 | Same decision. |

## 1. Placement and wiring

- App: `landingpage`. Models in `models.py` (`HealthPackage`, `PackageTest`), admin in `admin_packages.py` imported at the end of `admin.py`, builder in `landingpage/packages.py` (`get_packages_section(lang, ui, today=None)`), migrations `0013_packages_schema` (generated) and `0014_seed_packages` (inactive placeholders). Images through `imaging.py`.
- Template: `partials/section_packages.html` (section), `partials/package_card.html`, `partials/package_modal.html`. Included from `index.html` where `section_packages.html` is today.
- Static: `static/css/packages.css`, `static/js/packages.js` (slider glide, view-all, modal; deferred, under about 6 KB). Linked from `base.html` only when `packages_section` exists.
- Position: keep it directly after Insurance and before About (current order: Service enquiry, Doctors, Services, Insurance, Packages, About, Testimonials, FAQ, Contact). Reason: it is the commercial counterpart of insurance (what you can pay for), it follows the Info strip's "Offer packages" link target, and a light section after the dark insurance band alternates visual rhythm.
- Linking: the Info strip slot already targets `#packages`; the hero carousel CTA, if any, uses the same anchor. No change.
- Site-wide slide-up (`site.js`, `#main section[id] > .container`) keeps applying; the section must keep a `.container` child.

## 2. Hard-coded strings (all in `UI[lang]` in `views.py`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) | Used in |
|---|---|---|---|
| pk_eyebrow | Health checkup packages | باقات الفحص الصحي | section_packages.html |
| pk_heading | Make time for your health. | خصّص وقتاً لصحتك. | section_packages.html |
| pk_subtitle | Choose a package, then ask our team to confirm what it includes and when to visit. | اختر الباقة، ثم اسأل فريقنا للتأكد من محتوياتها وموعد الزيارة. | section_packages.html |
| pk_view | View | عرض | package_card.html |
| pk_navigate | Navigate | تصفح | package_card.html |
| pk_enquire | Enquire | استفسر | package_card.html, package_modal.html |
| pk_view_all | View all | عرض الكل | section_packages.html |
| pk_show_less | Show less | عرض أقل | section_packages.html |
| pk_more_tests | +{n} more tests | +{n} فحوصات أخرى | package_card.html |
| pk_price_confirm | Price: confirm with clinic | السعر: يرجى التأكد من العيادة | package_card.html |
| pk_save | Save {pct}% | وفّر {pct}٪ | package_card.html |
| pk_offer_ends | Offer ends {date} | ينتهي العرض {date} | package_card.html |
| pk_original_price | Original price | السعر الأصلي | package_card.html (visually hidden) |
| pk_offer_price | Offer price | سعر العرض | package_card.html (visually hidden) |
| pk_currency_fmt | SAR {amount} | {amount} ر.س | packages.py |
| pk_slider_label | Health checkup packages | باقات الفحص الصحي | section_packages.html |
| pk_prev / pk_next | Previous packages / Next packages | الباقات السابقة / الباقات التالية | arrows |
| pk_position | Showing packages {from} to {to} of {total} | عرض الباقات {from} إلى {to} من {total} | live region |
| pk_view_aria / pk_navigate_aria / pk_enquire_aria | View {title} / Go to {title} on the packages page / Enquire about {title} | عرض {title} / انتقل إلى {title} في صفحة الباقات / استفسر عن {title} | button `aria-label`s |
| pk_modal_close | Close | إغلاق | package_modal.html |
| pk_modal_label | Package details: {title} | تفاصيل الباقة: {title} | modal `aria-label` fallback |
| pk_badge_prefix | (none, badge numbers are digits) | digits shown as Arabic-Indic | package_card.html |
| pk_wa_message | Hello, I would like to enquire about the {package} package. | مرحباً، أود الاستفسار عن باقة {package}. | packages.py |
| pk_wa_message_priced | Hello, I would like to enquire about the {package} package (offer price {offer_price}, regular price {actual_price}). | مرحباً، أود الاستفسار عن باقة {package} (سعر العرض {offer_price}، السعر الأصلي {actual_price}). | packages.py |

Editing text later is a one-place change in `views.py`. The WhatsApp helper `build_wa_link` is reused unchanged: `packages.py` fills the placeholders and passes the finished message to it. When there is a valid offer the priced message is used; otherwise the plain one.

## 3. Visual design

CSS variables on `.packages` (one place):

```
--pk-bg: linear-gradient(180deg, #f4f9fd 0%, #e8f2fb 100%);
--pk-ink: #0b2f4a;  --pk-muted: #4a6670;  --pk-eyebrow: #0a8a73;
--pk-card-bg: #fff;  --pk-card-radius: 22px;  --pk-card-shadow: 0 10px 30px rgba(13,42,53,.10);
--pk-card-shadow-hover: 0 18px 40px rgba(13,42,53,.18);
--pk-active-bg: linear-gradient(135deg, #0f4766, #0a3050);  --pk-active-ink: #fff;
--pk-badge-bg: #e3f6f0;  --pk-badge-ink: #0a8a73;
--pk-btn-grad: linear-gradient(135deg, #0b7f9a, #0b8a6a);
--pk-gap: 20px;  --pk-cols: 1;  --pk-grid-cols: 1;
--pk-glide: 550ms;  --pk-ease: cubic-bezier(.22,.61,.36,1);
--pk-transition: 180ms;  --pk-dir: 1;  --pk-flip: 1;
```

- Section: light blue gradient, vertical padding 64px (40px mobile), max container 1240px.
- Header: eyebrow (small, uppercase, letter-spacing .14em, teal, leading 18x2px dash), H2 `clamp(2rem, 4vw, 3.2rem)` weight 800 navy, subtitle muted.
- Card: radius 22px, padding 30px, flex column. Number badge top start: 44px circle, mint fill, zero-padded digits from display order (`01`, `02`; Arabic-Indic digits in Arabic), derived from the position in the sorted list (not stored). Then H3 title (1.6rem bold), sub heading (muted, 1rem), test list, price block, actions.
- Two styles: **default** (white card, dark text, gradient primary button) and **active** (`.is-active`: dark navy gradient, white text, white primary button with navy text). Rule: the leading visible card of the slider is active; the class moves as the slider glides (section 6). In grid mode no card is active (all default). Recommendation for Q2: keep "leading visible card" for the first release; an admin "featured" flag is a later option.
- Slider (>= 992px): 2 cards visible; 576-991px: 2 cards visible with smaller padding; < 576px: 1 card plus a 12% peek of the next (`--pk-cols: 1.12`). The peek is included on mobile only to signal swipeability; desktop shows exact halves. Circular 44px arrows overlap the edges (`inset-inline-start/end: -10px`; -6px below 576px), same style as the Doctors arrows.
- "View all": a single centered outlined pill (min height 48px) below the slider with a down arrow that rotates 180 degrees when expanded.
- Pagination dots: not included (the reference shows none); arrows plus the live region are enough (Q4).

## 4. Card content and price display

- Title (H3), sub heading, price block, then the tests: first 5 tests (`TESTS_ON_CARD = 5`) as a compact checklist (`<ul>` with check icons); if more exist, `+N more tests` as a button-styled link that opens the View modal (hidden when the package has no ad image: then it is plain text, see View rules).
- Test names with Latin text or digits inside Arabic text are wrapped in `<bdi>` so ordering stays correct.
- Savings badge `Save X%` where `X = floor((actual - offer) / actual * 100)`, only when a valid offer exists and X >= 1.
- "Offer ends <date>" is shown when `offer_valid_until` is set and the offer is currently valid (date formatted per language: `12 Mar 2027` / Arabic-Indic digits with the Arabic month name).
- Currency format: English `SAR 1,250`, Arabic `١٬٢٥٠ ر.س`; whole numbers shown without decimals, `.50` kept as `1,250.50` when the value has a fraction. Prices wrapped in `<bdi dir="ltr">` (amount) so digits do not reorder. VAT: not stated on the card (Q6 recommends a single hard-coded note "Prices include VAT" only if the clinic confirms).
- Accessible markup:

```html
<p class="pk-price">
  <span class="visually-hidden">Original price</span><del class="pk-actual"><bdi dir="ltr">SAR 1,250</bdi></del>
  <span class="visually-hidden">Offer price</span><ins class="pk-offer"><bdi dir="ltr">SAR 900</bdi></ins>
</p>
```

### Price resolver (pure function, no Django imports; unit-tested)

```
def resolve_price(actual, offer, valid_from, valid_until, today):
    # today = date in Asia/Riyadh, resolved at render time (never cached)
    if actual is None and offer is None: return State('none')                   # hard-coded confirm note
    if actual is None:                   return State('none')                   # invalid (admin rejects); render defensively
    if offer is None:                    return State('actual', actual)
    started = valid_from is None or today >= valid_from
    not_ended = valid_until is None or today <= valid_until
    if started and not_ended and offer < actual:
        return State('offer', actual, offer, pct=floor((actual-offer)*100/actual), ends=valid_until)
    return State('actual', actual)                                              # expired, scheduled, or offer >= actual
```

Test cases (all required): (1) actual + valid offer -> offer; (2) actual only -> actual; (3) neither -> none; (4) offer only -> none (rejected by admin, defensive here); (5) offer expired (`valid_until` yesterday) -> actual; (6) offer not yet started (`valid_from` tomorrow) -> actual; (7) offer equal to actual -> actual (no strikethrough); (8) `valid_until` today -> still offer; (9) no dates -> offer always valid; (10) `pct` rounding (900 of 1250 -> 28).

## 5. Data model and admin

### 5.1 `HealthPackage`

| Field | Type | Notes |
|---|---|---|
| slug | SlugField(unique) | Generated from `title_en` when blank (editable). Used for `/packages/#<slug>`. |
| title_en / title_ar | CharField(80) | `title_ar` required when `is_active`. |
| subtitle_en / subtitle_ar | CharField(160) | The sub heading. `subtitle_ar` required when active. |
| badge_en / badge_ar | CharField(30), blank | Recommended addition: optional short label such as "Most popular" shown beside the number badge (cheap, no layout cost). |
| actual_price | DecimalField(10,2), null | >= 0. |
| offer_price | DecimalField(10,2), null | Requires `actual_price`; must be `< actual_price`; >= 0. |
| offer_valid_from / offer_valid_until | DateField, null | `until >= from`. Compared with today in Asia/Riyadh at render time. |
| ad_image_en / ad_image_ar | ImageField(`packages/originals/`) | Flyers contain text. Arabic falls back to English and the reverse. PNG/JPG/WebP, max 2 MB, min width 800 px, recommended 1200 x 1600; on save generate `packages/<slug>-<lang>-<w>.webp` at 640 and 1200 px plus a JPEG fallback of each (reuse `imaging`; original kept). |
| ad_image_alt_en / ad_image_alt_ar | CharField(160), blank | Default at render: the package title. |
| whatsapp_number | CharField(30), blank | Per-package override, normalised by `normalize_whatsapp`; blank uses `default_whatsapp()`. |
| is_active, sort_order | Boolean / PositiveInteger | Lower first, ties by id. |
| created_at / updated_at | DateTimeField | auto |

### 5.2 `PackageTest` (inline rows, per package)

`package` FK (cascade, `related_name='tests'`), `name_en` CharField(120), `name_ar` CharField(120, blank), `sort_order`. Decision: **per-package inline rows**: simplest for staff and for one-query prefetch; a shared test catalog (M2M, reusable names, one translation per test) is a future option if the clinic wants consistency across 20+ packages. Arabic test name falls back to English when blank (many test names are Latin abbreviations such as "CBC").

ER outline: `HealthPackage 1 --- * PackageTest`.

### 5.3 Validation

- `title_ar`/`subtitle_ar` required while active; offer price rules as above; negative prices rejected; slug unique.
- Active package with zero tests: admin warning (not an error).
- Ad image rules as above; `help_text`: "Use a flyer image with readable text. Arabic falls back to English and the reverse."

### 5.4 Admin (`admin_packages.py`)

- `HealthPackageAdmin`: `list_display` (title, actual price, offer price, offer status: Active / Scheduled / Expired / None computed against today in Riyadh, is_active, sort_order), `list_editable` (is_active, sort_order), `search_fields` (title_en, title_ar), fieldsets with EN and AR side by side, readonly ad-image previews, prefer deactivate (bulk delete removed; delete for superusers only, as in Doctors).
- `PackageTestInline` (TabularInline, columns name_en, name_ar, sort_order, `extra=3`).
- Optional convenience: an admin action/field "paste tests, one per line" that creates rows (`Name EN | Name AR` per line). Marked optional for the first release.
- Staff group: add/change on packages and tests, change-only for superuser-only delete; settings model not needed.

### 5.5 Seed

Migration `0014` creates five **inactive** placeholders (Gold checkup, Platinum checkup, Liver panel, Vitamin panel, Fatigue panel) with `[PLACEHOLDER]` marked Arabic text, no prices and no images. Real names, tests, prices and ad images come from the clinic (Q1). Nothing is visible publicly until activated.

## 6. Slider and glide

- Implementation: `.pk-track` is an `overflow-x: auto` flex list with CSS `scroll-snap-type: x mandatory` (native touch swipe and keyboard scrolling work without JS). The script animates `scrollLeft` with `requestAnimationFrame` and a chosen easing, because native `behavior: smooth` cannot control duration or easing. No library (the whole script is about 5 KB).
- Glide: one card per arrow click (`step = card width + gap`), duration 550 ms (`--pk-glide`), easing `cubic-bezier(.22,.61,.36,1)` implemented as a tiny cubic-bezier solver or the closest closed form (`1 - (1 - t)^3`), settle exactly on the snap position. Loop outline:

```
function glideTo(target):                 # target scrollLeft, clamped to [0, max]
    start = track.scrollLeft; t0 = now; track.style.scrollSnapType = 'none'
    frame(t): p = min(1, (t - t0) / DURATION); track.scrollLeft = start + (target - start) * ease(p)
              updateActive(); if p < 1: raf(frame) else: restore snap; updateArrows(); announce()
```

  A new click while gliding retargets from the current position (cancel the running frame).
- Snap logic: after a user swipe or drag ends (`scrollend`, with a `scroll` timeout fallback) the browser snaps natively; JS only calls `updateActive()`, arrows and the live region.
- Active style: `updateActive()` finds the leading visible card (the first card whose start edge is within half a card of the track start) and moves `.is-active`. All colour properties of the card (background, text, buttons, badge) share `transition: ... var(--pk-glide) var(--pk-ease)` so the dark style crossfades while the track glides.
- Mouse drag: optional, off in the first release (touch swipe and arrows are enough; Q5 lists it).
- Arrows: disabled at the ends (`disabled`, `aria-disabled`); no looping; no autoplay (Q3 recommends none). Hidden when all cards fit.
- Keyboard: the track (`tabindex="0"`, `role="region"`, `aria-label`) handles Left/Right (mirrored in RTL) and Home/End; Tab moves through each card's buttons; focus is not trapped.
- Live region (`aria-live="polite"`): `pk_position` after each glide: "Showing packages 2 to 3 of 5".
- RTL: the track is `dir="rtl"`, so scroll positions are negative; the script uses `Math.abs(scrollLeft)` and a sign `rtl ? -1 : 1`, and arrows swap sides with `inset-inline`. No duplicate CSS.
- Small hovers (always on, no reduced-motion rule): card lift 4px + deeper shadow, buttons lift 2px + arrow nudge (mirrored in RTL), transitions 150-200 ms. Movements stay small.

## 7. "View all" and modes

| State | Mode | Layout | Cards | Arrows | Active style | Button |
|---|---|---|---|---|---|---|
| Default | slider | flex track, `--pk-cols` visible | all in HTML, off-screen ones reachable by scroll | shown when overflow | leading visible card | "View all" (down arrow) |
| Expanded | grid | CSS grid, 3 columns >= 1200px, 2 columns 576-1199px, 1 column below | all visible | hidden | none | "Show less" (arrow rotated) |

- One `View all` button, inside the section, below the slider, outside any card; hidden when everything already fits without scrolling (`scrollWidth <= clientWidth`) and re-evaluated on resize.
- Toggle: `aria-expanded`, `aria-controls="pk-track"`, label swapped from `data-more/data-less`. All cards are already in the initial HTML; nothing is fetched. Transition: the track's `max-height`/opacity fades over 250 ms (small), no layout jump larger than the card height. On expand the first card stays in place (no scroll jump); on collapse the section top scrolls into view only if it is above the viewport. Focus stays on the toggle button.

## 8. Buttons

Layout: **Enquire** full width on top (primary), **View** and **Navigate** side by side below (secondary, outline), at every breakpoint; below 360px the two secondary buttons stack. Reason: Enquire is the conversion action, and the arrangement matches the reference card's single large button. Tap targets >= 48px; each button's accessible name includes the title (`pk_*_aria`).

- **View**: opens a Bootstrap 5 modal (`data-bs-toggle="modal"`, one shared `#pk-modal` in `package_modal.html`, filled from the card's `data-*` attributes) with the ad image for the active language (fallback to the other language), the package title as the modal title (`aria-labelledby`), and the Enquire button repeated. Bootstrap provides ESC, backdrop click, focus trap, focus return and scroll lock. The image is `loading="lazy"` and only requested when the modal opens (its `src` is set from `data-src` on `show.bs.modal`); `width`/`height` (or `aspect-ratio` from the stored dimensions) are reserved so there is no layout shift. A package with no ad image hides its View button, and the "+N more tests" text is then plain. Q7 recommendation: hide, and show the full test list on the future packages page.
- **Navigate**: links to the packages page, `/packages/#<slug>` (EN) and `/ar/packages/#<slug>` (AR), matching the site's `/ar/` prefix strategy. Hidden on every card while `PACKAGES_PAGE_ENABLED = False`; flipping the constant shows it everywhere with no template edit. The page itself is out of scope.
- **Enquire**: server-built link `build_wa_link(number, message)`; number = the package's `whatsapp_number`, else `default_whatsapp()`; no number -> the button is hidden (also in the modal). `target="_blank" rel="noopener noreferrer"`, plus a visually hidden "(opens WhatsApp)" like the other sections. Sample URLs (number `966500000000`):
  - EN: `https://wa.me/966500000000?text=Hello%2C%20I%20would%20like%20to%20enquire%20about%20the%20Platinum%20checkup%20package.`
  - AR (priced): `https://wa.me/966500000000?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%D9%8B%D8%8C%20%D8%A3%D9%88%D8%AF%20%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%20%D8%B9%D9%86%20%D8%A8%D8%A7%D9%82%D8%A9%20%D8%A7%D9%84%D9%81%D8%AD%D8%B5%20%D8%A7%D9%84%D8%A8%D9%84%D8%A7%D8%AA%D9%8A%D9%86%D9%8A%20%28%D9%A9%D9%A0%D9%A0%20%D8%B1.%D8%B3%29.` (the full priced template is encoded the same way by `build_wa_link`).

### Packages page contract (not built)

URL `/packages/` and `/ar/packages/`, anchors `#<slug>` per package; view context: all active packages with all tests, resolved prices, both ad images; SEO: unique `<title>` and meta description per language, one H1, canonical, hreflang pair, entry in `sitemap.xml` (only when `PACKAGES_PAGE_ENABLED`). Structured data `Offer` (`price`, `priceCurrency: SAR`, `priceValidUntil`) is emitted only for packages whose offer is currently valid and whose prices are set.

## 9. Rendering, cache, fallbacks

- `get_packages_section(lang, ui, today=None)`: two queries on a cold cache (`HealthPackage` active ordered, `PackageTest` through `prefetch_related`); the default number comes from `default_whatsapp()` (counted as in the other sections: the target is 2 for the package data plus the existing shared number read). Cached **raw data** per language (`packages_raw:<lang>`, 3600 s, default cache backend); prices, offer validity (today in Asia/Riyadh), the savings badge, the WhatsApp links and the number badges are computed at render time, so an expired offer never comes from the cache.
- Invalidation: `post_save`/`post_delete` on `HealthPackage`, `PackageTest`, and `InfoSlot` (default number) delete both language keys.
- No active packages or a `DatabaseError` (logged) -> section omitted, page still renders; the navbar link and Info strip link then point at a missing anchor (acceptable; same as other sections).

## 10. HTML outline

```html
<section id="packages" class="packages" aria-labelledby="packages-title" lang dir>
  <div class="container pk-container">
    <p class="pk-eyebrow">..</p><h2 id="packages-title" class="pk-title">..</h2><p class="pk-subtitle">..</p>
    <div class="pk-slider" data-mode="slider">
      <button class="pk-arrow pk-prev" aria-label>..</button>
      <ul id="pk-track" class="pk-track" role="region" aria-label tabindex="0">
        <li class="pk-card [is-active]" data-package-slug="gold" data-active="true|false" data-ad-src data-ad-alt data-title>
          <span class="pk-num">01</span> <h3 class="pk-card-title">..</h3> <p class="pk-sub">..</p>
          <ul class="pk-tests"><li>..</li>...</ul> <button class="pk-more">+3 more tests</button>
          <p class="pk-price">..</p>
          <div class="pk-actions"><a class="pk-btn pk-btn-primary" href=wa>Enquire</a><button class="pk-btn pk-btn-outline">View</button><a class="pk-btn pk-btn-outline" href="/packages/#gold">Navigate</a></div>
        </li>...
      </ul>
      <button class="pk-arrow pk-next" aria-label>..</button>
      <p class="visually-hidden" id="pk-status" aria-live="polite"></p>
    </div>
    <button class="pk-viewall" aria-expanded="false" aria-controls="pk-track" data-more data-less>View all <svg/></button>
  </div>
  <!-- single shared modal from partials/package_modal.html -->
</section>
```

Off-screen cards stay in normal flow (scrollable overflow), not `display:none`, and are reachable by keyboard.

## 11. Responsive table

| Width | Cards visible | Grid columns (View all) | Buttons |
|---|---|---|---|
| >= 1200px | 2 | 3 | Enquire full width; View + Navigate side by side |
| 992-1199px | 2 | 2 | same |
| 576-991px | 2 (tighter padding) | 2 | same |
| < 576px | 1 + 12% peek | 1 | same; View/Navigate stack below 360px |

## 12. Accessibility and SEO checklist items

One H2 and one H3 per package; real `<ul>` for the card list and the tests; labelled slider region and arrows; live position announcements; contrast AA in both card styles (check the struck price and the savings badge on the dark card: use `rgba(255,255,255,.75)` or lighter for the strikethrough); visible focus rings; no CLS when the active style changes or the modal opens; all package text in the initial HTML; the card layout does not depend on the ad image.

## 13. Acceptance criteria

- [ ] Staff can add, edit, reorder and deactivate a package, edit its tests and prices, and upload ad images; changes appear without a code change.
- [ ] Section text and button labels come from `UI` (hard-coded, both languages); nothing textual is editable in admin except the package data.
- [ ] Each card shows title, sub heading, tests, actual price struck through and offer price, and the View, Navigate (when enabled) and Enquire buttons.
- [ ] The slider glides with easing (about 550 ms), supports swipe and keyboard, and mirrors in RTL.
- [ ] The dark active style follows the leading visible card and crossfades.
- [ ] The single View all button (inside the section, outside the cards) shows all packages in a grid with no slider; Show less restores the slider.
- [ ] View opens an accessible modal with the ad image in the active language (fallback to the other language); focus is trapped and restored; hidden when no image.
- [ ] Navigate is hidden until `PACKAGES_PAGE_ENABLED` is on, then goes to `/packages/#<slug>` (or `/ar/...`).
- [ ] Enquire opens WhatsApp with the package name in the active language; no number -> hidden.
- [ ] An expired or not-yet-started offer reverts to the actual price automatically; invalid price input is rejected in admin.
- [ ] All active packages are in the initial HTML.
- [ ] Hover movements are small and there is no `prefers-reduced-motion` override.
- [ ] Keyboard and screen-reader pass, CLS 0, Lighthouse accessibility >= 95.
- [ ] At most 2 package queries on a cold cache, 0 when warm.
- [ ] Existing tests pass; new tests cover the price resolver (cases 1-10), the builder, cache invalidation, admin validation, WhatsApp links (EN and AR) and the omitted-section fallback.

## 14. Out of scope

Online payment or booking, a cart, package comparison, reviews, editable section text in admin, the packages page implementation (contract only), a REST API.

## 15. Open questions

1. Real package names, tests, prices, ad images and Arabic wording (and per-package WhatsApp numbers, if any).
2. Dark card: leading visible card (spec default) or an admin "featured" flag? Recommendation: leading visible card for now; add the flag later if the clinic wants a fixed highlight.
3. Autoplay? Recommendation: none (user control, no motion competing with the glide).
4. Pagination dots? Recommendation: no.
5. Mouse drag on desktop? Recommendation: not in the first release.
6. VAT: do prices include VAT, and should the card say so? Recommendation: add one hard-coded line only after the clinic confirms.
7. View button when a package has no ad image: hide (recommended) or open a text modal with the tests and prices?
8. Navigate before the packages page exists: hidden (spec default).
9. Per-package tests (recommended) versus a shared test catalog later.
10. Arabic digit style for prices and badges (spec uses Arabic-Indic like the rest of the site) and the currency wording ("ر.س" vs "ريال").
11. Offer-date display format and whether "Offer ends" should show at all.

# Spec: Info Strip Slider (Safa Makkah Polyclinic 2)

## 1. Purpose
A slim dark strip directly under the hero carousel that shows quick-contact "slots" (offers, hours, location, phone, email). Patients get the key facts and one-tap actions without scrolling. It appears on `/` and `/ar/` (RTL).

## 2. Slots (fixed set)
Every slot has **one heading and one value line**. The heading is **fixed in code** (English and Arabic in the `UI` dict in `views.py`). The value comes from the database, except the packages label, which is fixed.

| Key | Heading (fixed in code) | Value (one line) | Action |
|---|---|---|---|
| `packages` | "Offer Packages" | "View packages →" (fixed in code) | The value is a link to `#packages` |
| `hours` | "Opening hours" | Database text, e.g. "6 AM – 11 PM, every day" | None |
| `location` | "Location" | Database text, e.g. "Batha, Riyadh - Near Batha Metro" | Optional single link (maps URL) on the value |
| `phone` | "Call our clinic" | One or two numbers typed as text in one field, separated by " · " (known clinic mobile: `+966 56 633 1262`) | Each number is turned into a `tel:` link automatically |
| `email` | "Email" | Address from the database | Turned into a `mailto:` link automatically |

Each slot has an outlined rounded icon tile (inline SVG, `aria-hidden`), a bold heading and a lighter value line. Slots are separated by 1px vertical dividers.

## 3. Behaviour
- Built with the Swiper library (CDN, loaded only when the strip has slots). Desktop (>= 992px): 3 slots visible; tablet: 2; mobile: 1. It advances one slot every 5 s, always in one direction (endless loop, no slide back), with a 600 ms sliding animation. Swiper animates with CSS transitions, so it plays even when the OS asks for reduced motion, matching the site-wide always-on decision. No progress bar (unlike the hero carousel).
- Pauses on hover and while keyboard focus is inside; a visible Pause/Play button is always available when slots move (WCAG 2.2.2); hidden when every slot fits. Swipe on touch screens and Left/Right arrow keys work (Swiper); no prev/next arrows (not in the mock).
- Progressive enhancement: all enabled slots are in the HTML. Before or without JavaScript the strip is a native horizontally scrollable row sized like the final layout (no wrapping, so no layout shift when Swiper starts).
- In `/ar/`: digits shown in the strip use **Arabic-Indic numerals** (٠١٢٣٤٥٦٧٨٩) in the hours and location text and in displayed phone numbers (`+966 56 633 1262` shows as `٩٦٦+ ٥٦ ٦٣٣ ١٢٦٢`; the number keeps LTR order via `<bdi dir="ltr">`); the English page keeps Western digits. Conversion happens at render time from the stored text (editors always type normal digits), via one template filter `arabic_digits`. `tel:` hrefs always stay ASCII digits, and an email address is never converted. Layout mirrors, the arrow in "View packages →" flips, phone numbers and the email stay LTR (`<bdi dir="ltr">`).

## 4. Data and admin
- Django model `InfoSlot` managed in Django admin (matches the existing `Slide` / `PageSeo` pattern). `key` is a fixed choice list in code: editors cannot add new slot types, and cannot change headings (they are in the `UI` dict).
- Fields: `key`, `is_enabled`, `order`, `value`, `value_ar`, `link_href`. **One link field only.** No heading fields.
- `value` is the single text the visitor sees (and `value_ar` its Arabic version, optional, falls back to English). For `phone` it holds the numbers as typed (e.g. `011 404 0188 · 056 998 6270`); for `email` the address. The code builds the links at render time: each number in a `phone` value becomes `tel:` (digits only; a number typed with `+966` is used as is, a local number with a leading `0` gets `+966` in place of the `0`), an `email` value becomes `mailto:`. So editors never type `tel:` or `mailto:` and never maintain a second field.
- `link_href` is optional and used only by `location` (a maps `https:` URL wrapped around the value). It is ignored for other keys. `packages` needs no value (fixed label and `#packages` link). Flat columns, so one query returns everything; numbers and the email are the same in both languages, so for `phone` and `email` `value_ar` stays blank.
- Admin: `list_editable` for `is_enabled` and `order`; Arabic fields optional and fall back to English.
- Rendering: partial `partials/info_strip.html` included after `hero_carousel.html` in `index.html`; data from a helper `get_info_slots(lang)` in `views.py`.
- Initial data via a seed command like `seed_carousel` (idempotent, fills blanks only). The phone slot is seeded with the clinic mobile `+966 56 633 1262` (`tel:+966566331262`). The same number must be used in `SITE["phone"]` (currently a TODO placeholder), the footer and the JSON-LD `telephone`, so name, address and phone stay identical everywhere.

## 5. Requirements
| # | Requirement |
|---|---|
| R1 | All enabled slots are in the DOM at page load, in order, server-rendered (no fetch after load) |
| R2 | `tel:` and `mailto:` links work on mobile: generated from the `value` text (E.164 in `href`, text shown as typed); an unparseable number is shown as plain text, not a broken link |
| R3 | A missing record or a database error never breaks the page: the strip is omitted or shows safe defaults, the page returns 200, the error is logged |
| R4 | Cold cache: at most 1 database query; warm cache: 0 queries. Cache the built slot list per language; invalidate on `InfoSlot` save/delete |
| R5 | No layout shift: the strip has reserved height at every breakpoint, icons are inline SVG, JS only toggles transforms |
| R6 | Keyboard: every link and the Pause button reachable in DOM order with a visible focus ring; no keyboard trap |
| R7 | Screen reader: `role="region"` with an `aria-label`; each slot is announced as a group (Swiper's accessibility module adds "n / total" labels); auto-advance never moves focus; live region is off while auto-advancing |
| R8 | Colour contrast >= 4.5:1 for text on the dark background, 48px minimum touch targets for links |
| R9 | Lighthouse accessibility >= 95 on `/` and `/ar/` |
| R10 | Reduced motion: see open question 7 |

## 6. Visual notes (from the mocks)
Dark navy background (heading and value layout as section 2; the mock's two-line hours and location are merged into one value line), teal accent for titles (close to the carousel's active-indicator colour `#7fe3ee`), light grey value text, icon tiles with a thin teal outline, underlined links for phone and email. Height about 86px on desktop.

## 7. Acceptance tests
| Test | Pass when |
|---|---|
| View source | All enabled slots present in HTML; disabled ones absent |
| Disable a slot in admin | Strip updates after the cache is invalidated |
| Delete all slots | Strip disappears, page is still 200 |
| Change a phone number in admin | New number appears in the strip and its generated `tel:` link after the cache is invalidated |
| Two numbers in one value | Two separate `tel:` links, separator shown as text |
| Break the DB (test settings) | Page still renders, error logged |
| Phone / email on a phone | Dialer / mail app opens with the right value |
| `/ar/` | Mirrored layout, Arabic text, Arabic-Indic digits in hours, location and phone text, LTR phone and email, ASCII digits in every `tel:` href, email unchanged |
| Query count | 1 query cold, 0 warm (`assertNumQueries`) |
| Keyboard and screen reader | Pass R6, R7 |
| Lighthouse | Accessibility >= 95, CLS 0 on both pages |

## 8. Out of scope
Adding new slot types from admin, public-facing forms, a custom admin UI beyond Django admin, analytics, a REST API.

## 9. Open questions
1. The mock shows two lines for hours and location where the bold line is the value ("6 AM – 11 PM", "Batha, Riyadh") and the second is a note ("Every day", "Near Batha Metro"). This spec uses one heading plus one value line instead ("Opening hours" / "6 AM – 11 PM, every day"; "Location" / "Batha, Riyadh - Near Batha Metro"). Confirm the wording and that the heading text is right.
2. Location: the mock says "Batha, Riyadh / Near Batha Metro" but the clinic is in Makkah. What is the correct text? Should it also match the NAP in `SITE` and the JSON-LD?
3. Known: clinic mobile is `+966566331262` (shown as `+966 56 633 1262`). Still unconfirmed: is it the only phone number (the mock showed two landline/mobile numbers, `011 404 0188` and `056 998 6270`, which look like another clinic)? The mock email `info@newsafamakkah.com` also needs confirming. Should the displayed number be international (`+966 56 633 1262`) or local (`056 633 1262`)?
4. Arabic wording for the fixed headings and the hours/location values needs native-speaker review.
5. Decided: Arabic-Indic digits in the Arabic strip (see section 3). Still open: should the same rule apply to the rest of the Arabic page when it is translated?
6. Hours text: generated from `SITE['hours']` (one source of truth, but the mock shows one line "6 AM – 11 PM / Every day" while `SITE` has Friday different) or entered by hand in the slot?
7. Reduced motion: the site deliberately ignores the OS setting (animations always on). Should the strip follow that, or stop auto-advance and show all slots statically when reduced motion is requested? Recommendation: follow the site decision but keep the Pause button.
8. Which staff may edit slots (superuser only, or a "Content editors" group with change permission)?
9. Cache backend: local-memory (per process, simplest) or a shared one (Redis, file) in production?
10. Items per view and interval: 3 / 2 / 1 slots and 5-6 seconds assumed; confirm. Should it loop continuously or stop at the last slot?
11. Does "View packages →" always go to `#packages`, and does the location slot link to Google Maps?
12. The start of the original request was not received (only the acceptance list and output rules); anything it specified beyond this spec needs to be added.

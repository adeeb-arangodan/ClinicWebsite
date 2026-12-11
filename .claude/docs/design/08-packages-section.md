# Health Checkup Packages: implementation notes

Implements `.claude/docs/spec/packages-section-spec.md`. Where the spec and the code differ, the code is described here.

## What was built
- Models `HealthPackage` and `PackageTest` (migration `0013`), five inactive placeholder packages (`0014`). Flyer images: PNG/JPG/WebP, max 2 MB, min 800 px wide; `imaging.make_ad_variants` writes `packages/<slug>-<lang>-640|1200.webp|jpg`.
- `landingpage/packages.py`: `resolve_price` (pure), `get_packages_section(lang, ui, today=None)`, `PACKAGES_PAGE_ENABLED = False` (shows "Navigate" when True). Date-independent data is cached as `packages_raw:<lang>`; prices, offers, savings and WhatsApp links are computed on every render (Riyadh date, fixed UTC+3).
- Admin `admin_packages.py`: list with offer status (Active / Scheduled / Expired), inline tests, delete for superusers only, warning for an active package with no tests.
- Templates `section_packages.html`, `package_card.html`, `package_modal.html`; `static/css/packages.css`, `static/js/packages.js` (rAF glide 550 ms, active card follows the leading visible card, View all grid toggle, shared Bootstrap flyer modal).
- Text is hard-coded in `views.UI` (`pk_*` keys, EN + AR). `SITE['packages']` removed.

## Decisions / deviations
- The first card is `is-active` in the HTML (no flash before the script runs). In grid mode no card is active.
- Below 576 px the arrows are hidden (swipe plus the 12% peek); the spec had them overlapping the card edge, which covered card text.
- The number inside the price sits in `<bdi dir="ltr">` and the currency word outside, so Arabic reads "٩٠٠ ر.س".
- The Arabic strings are proposals and need a native reader.

## Using it
Admin > Health packages: set title, sub heading, tests, prices and flyers, tick Active. Nothing shows until at least one package is active. After editing data from a shell (not the admin) restart the server: the cache is per process.

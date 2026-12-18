# Clinic gallery section (replaces About): implementation plan

Status: plan, nothing implemented. Spec: `.claude/docs/spec/clinic-gallery-section-spec.md` (read it first). One piece of work, one commit.

## 0. Findings that shape the design

1. The About section is `partials/section_about.html`: English-only TODO text plus the static photo `img/clinic/safa-makkah-polyclinic-2-reception.jpg`. `index.html` (line 72) includes it. No navbar link to `#about` exists. The new section keeps `id="about"`.
2. Reuse, do not rewrite:
   - `imaging.make_ad_variants(src, dest_stem, widths)` and `imaging.remove_variants(...)` (webp + jpg).
   - The `Department` / `HealthPackage` image pattern: validator, variants in `save()`, cleanup on replace/clear/delete, `post_delete` receiver.
   - The cache pattern of `departments.py` (`_raw(lang)` cached 3600 s, receiver clears the keys).
   - The shared slider `static/js/slider.js` (hooks `data-slider`, `data-mode`, `data-position`, `data-track`, `data-card`, `data-prev`, `data-next`, `data-viewall`, `data-viewall-label`, `data-status`).
   - Admin registration by an import at the end of `admin.py` (like `admin_doctors`, `admin_insurance`, `admin_packages`).
3. The eyebrow / H2 / subtitle look matches Departments. Decision: `gallery.css` carries its own `gl-` copy now, so the shipped `departments.css` is not touched. Sharing the rules is a later clean-up (spec Q5).
4. The section is optional: the builder returns `None` when there are no active photos, so neither the section nor its CSS link is rendered until staff upload the first photo. Only the tags are seeded, never photos.
5. Slider vs static: three photos or fewer render a static grid (no `data-slider` attributes at all); more than three use `slider.js` with "View all photos". No change to `slider.js` is expected.

## A. Models (`models.py`, migration `00NN_gallery_schema`, generated)

Constants: `GALLERY_CACHE_KEYS = ('gallery_raw:en', 'gallery_raw:ar')`, `GALLERY_IMAGE_WIDTHS = (640, 1280)`, `GALLERY_IMAGE_MAX_BYTES` 3 MB, `GALLERY_IMAGE_MIN_WIDTH = 1200`, `validate_gallery_image` (PNG/JPEG/WEBP, size, minimum width, landscape: width >= height).

**`ClinicPhotoTag`**: `name_en`, `name_ar` (60, required), `slug` (unique, auto from the English name using a unique-slug helper like `HealthPackage._unique_slug`), `sort_order`, `is_active`. `Meta.ordering = ('sort_order', 'id')`.

**`ClinicPhoto`**: `image` (`upload_to='gallery/originals/'`, validator), `tag` (FK to `ClinicPhotoTag`, `PROTECT`), `title_en`, `title_ar` (120, optional), `alt_en` (160, required), `alt_ar` (160, required when the photo is active, enforced in `clean()`), `featured`, `sort_order`, `is_active`, `created_at`, `updated_at`. `Meta.ordering = ('sort_order', '-created_at')`.

Hooks:
- `save()`: remember the previous row; call `super().save()` (the primary key is needed for the file stem); build variants with `make_ad_variants(image, stem, GALLERY_IMAGE_WIDTHS)`, stem `gallery/<tag-slug>-<pk>`; remove old variants when the image is replaced, cleared or the tag (and so the stem) changes. Mirror `HealthPackage.save` so no orphan files stay behind.
- `image_urls()`: small and large webp/jpg URLs for `srcset`; tolerant of missing files.
- `post_delete` receiver: remove variants and the original.
- One receiver on both models clears `GALLERY_CACHE_KEYS` on save and delete.

**Data migration `00NN+1_seed_gallery_tags`**: idempotent (by slug) starter tags: Clinic environment, Reception, Waiting area, Consultation room, Laboratory, Pharmacy, Opticals, Dental clinic, Treatment room, Building exterior, with drafted Arabic names (flagged for native review). No photos.

## B. Builder `landingpage/gallery.py` (new)

- `_raw(lang)`: cached rows of active photos (a photo keeps showing even if its tag was later deactivated); ordered featured first, then `sort_order`. Per photo: id, tag name (language), alt (language, fallback English), title, image URLs, `featured`. A photo whose files are missing on disk is skipped and logged as a warning.
- `get_gallery_section(lang, ui)` returns `{eyebrow, heading, subtitle, photos, count, slider (count > 3), labels}` or `None` (empty or `DatabaseError`).
- The subtitle fills `{clinic}` and `{city}` from `SITE`; Arabic names come from `UI`.

## C. Strings and view

`gl_*` keys in `UI['en']` and `UI['ar']` in `views.py` exactly as in the spec section 2 (`gl_eyebrow`, `gl_heading`, `gl_subtitle`, `gl_slider_label`, `gl_view_all`, `gl_show_less`, `gl_prev`, `gl_next`, `gl_position`, `gl_open_aria` only if a lightbox is built later). Add `'gallery_section': get_gallery_section(lang, UI[lang])` to the context. Nothing is removed from `SITE` (About only read `site.name`, `site.city`, `site.country`).

## D. Templates and static

- Delete `partials/section_about.html` and `static/img/clinic/safa-makkah-polyclinic-2-reception.jpg` after a grep shows no other reference (check `index.html` og/preload tags, JSON-LD `image`, README/docs).
- Add `partials/section_gallery.html` (`<section id="about" aria-labelledby>` with a `.container` child for the slide-up; a `ul` of `li` photos; slider attributes only when `slider`) and `partials/gallery_photo.html` (`<picture>` webp + jpg `srcset` 640/1280, explicit `width`/`height`, `loading="lazy"`, `decoding="async"`, `alt`, caption pill with the tag name).
- `static/css/gallery.css` (prefix `gl-`; variables on `.gl-section`): grid `1.5fr 1fr 1fr`, gap 16 to 18 px, cards radius 22px with fixed height about 225 px (then `aspect-ratio` when narrower), `object-fit: cover`; pill bottom-start via logical properties, cream background, navy 600 text; hover scale 1.03 over 300 ms; breakpoints 992 px (two columns, first photo spans both) and 576 px (one column or swipe row); one and two photo layouts; slider-mode and View-all grid styles mirroring `departments.css`; RTL by logical properties; no `prefers-reduced-motion` override (site decision).
- `base.html`: link `css/gallery.css` when `gallery_section` exists; load `slider.js` when `gallery_section.slider` (alongside the existing conditions for packages and departments).

## E. Admin `landingpage/admin_gallery.py` (new, imported at the end of `admin.py`)

- `ClinicPhotoTagAdmin`: list name_en, name_ar, photo count (annotation), `sort_order`, `is_active`; `list_editable` for the last two; prepopulated slug; delete blocked by `PROTECT` with a readable message.
- `ClinicPhotoAdmin`: 60 px thumbnail, tag, alt_en, featured, is_active, sort_order; filters by tag and `is_active`; `list_editable` sort_order / is_active / featured; search alt_en and title_en; fieldsets Photo (image, preview, tag), Texts (alt EN/AR, titles), Visibility; help text on size, width and consent ("do not show identifiable patients without written consent"); delete superuser only.
- Bulk upload is deferred (spec Q4).

## F. Tests (`tests.py`, temporary `MEDIA_ROOT` like `DP_MEDIA` / `PK_MEDIA`)

- `GalleryModelTests`: validator (type, size, width, landscape); variants created on save and removed on replace, clear, tag change and delete; `PROTECT` on tag; slug unique with collision; alt rules; `image_urls()`.
- `GallerySectionTests`: `None` when empty or `DatabaseError`; inactive photos hidden; featured first; EN and AR text (tag, alt, heading); cache invalidated by photo and tag saves/deletes; missing file skipped; more than three photos give slider markup, three or fewer give none; no "TODO" or "Makkah" place text in the section HTML; About section and old static image gone; `id="about"` present once.
- `GalleryAdminTests`: add a photo with a tag; list shows thumbnail; non-superuser cannot delete.
- Existing 161 tests must still pass.

## Order of work

1. Models, migrations (schema + tag seed), model tests.
2. Builder, `UI` strings, view wiring, builder tests.
3. Templates, CSS, `base.html`; remove the About section and old image.
4. Admin and admin tests.
5. Verification below; one commit "Add clinic gallery section replacing About". Do not push unless asked.

## Verification

- `py manage.py check`, `py manage.py makemigrations --check`, `py manage.py test landingpage`.
- Headless Chrome (puppeteer-core in the scratchpad) with temporary test photos created in the shell and deleted afterwards (including their files): EN and AR at 1400, 800 and 375 px; 3 photos (static) and 5 photos (slider, arrows, View all, Show less); proportions against `Capture.PNG`, pill position and RTL mirroring, no horizontal overflow, no console errors, lazy loading and no layout shift.
- Regression: Departments and Packages sliders behave as before.
- Grep: no leftover `section_about` or `safa-makkah-polyclinic-2-reception`; no TODO text in the section HTML.

## Risks and open points

- Removing About drops the planned 150-word SEO copy (spec Q1); the short subtitle replaces it.
- Variants need the primary key: save, then build variants, and clean up on every change path (same as `HealthPackage.save`) to avoid orphan files.
- The section stays hidden until the first real photo is uploaded; the reference images are illustrative and must not ship.
- Arabic tag names and subtitle are drafts needing native review.
- A missing media file in production must not break the page (skip and log).
- The subtitle sentence assumes reception, laboratory and pharmacy photos; it is fixed text until spec Q3 (editable text) is decided.

## As built (notes)

- Models `ClinicPhotoTag` and `ClinicPhoto` (migration `0017`), seed of ten starter tags (`0018`, Arabic names are drafts), builder `landingpage/gallery.py`, templates `section_gallery.html` and `gallery_photo.html`, `static/css/gallery.css`, admin `admin_gallery.py`. The About section and its static reception photo are removed; the new section keeps `id="about"`.
- The section is hidden until the first active photo exists (no photos seeded). Three photos or fewer: static grid (`gl-n1/2/3`; three give the 1.5 : 1 : 1 row of the reference). Four or more: shared `slider.js` with arrows and "View all photos".
- A photo whose variant files are missing on disk is skipped and logged. A replaced original is deleted too.
- Cache `gallery_raw:<lang>` is process-local: photos created from a separate shell are not seen by a running server until it restarts or an admin save clears the cache (the admin path clears it).
- Checked in headless Chrome (EN/AR at 1400, 800, 375) with temporary photos, then removed. Tests: 176 pass (15 new).
- Not built (as planned): lightbox, bulk upload, editable heading/subtitle, JSON-LD `ImageObject`s.

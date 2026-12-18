# Clinic gallery ("Your clinic experience") section: spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (Desktop). Pale section background, eyebrow "YOUR CLINIC EXPERIENCE", very large navy H2 "A welcoming space for care.", grey subtitle, then a row of three rounded photos (the first one wider) with a white caption pill ("Clinic environment", "Laboratory", "Pharmacy") sitting on the bottom-start corner of each photo.

**Replaces the current "About Safa Makkah Polyclinic 2" section** (`partials/section_about.html`: English-only TODO text plus one static reception photo). The clinic photos and their tags (Reception, Laboratory, Pharmacy, ...) are uploaded and managed in the admin, not hard-coded.

## 0. Decisions and corrections

| Item | Decision |
|---|---|
| Replaces About | Remove `section_about.html` and the `img/clinic/safa-makkah-polyclinic-2-reception.jpg` static file; include the new `partials/section_gallery.html` at the same place in `index.html`. The new section keeps the id `#about` so any existing link or anchor still lands here (no navbar link to it exists today). |
| SEO loss to note | The About block was meant to hold 150+ words of clinic story, mission, facilities (TODO in the code). The new section carries only a short subtitle. If that copy is still wanted for SEO, it goes into the subtitle (admin-editable, see 3) or a later "About" page. Open question Q1. |
| Placeholder subtitle | The reference says "Illustrative healthcare imagery. Replace with verified clinic photos before publishing." That is a design placeholder: do **not** copy it. Real subtitle in section 2. |
| Location | Riyadh. "Safa Makkah" is the clinic name only. No Makkah place names in any text, alt or tag. |
| Language | `UI['en'|'ar']` dictionaries + `*_en/_ar` fields (no Django i18n), same as Doctors, Packages, Departments. |
| Tags | A **tag** is a short reusable label (Reception, Laboratory, Pharmacy, Waiting area, Consultation room, ...) managed as its own small model so spelling and Arabic translation are written once. Each photo has **one tag** shown as the caption pill (Q2 asks about several). |
| Photos | Uploaded by staff in the admin; the site builds optimised web variants, like the Department and Package images. |

## 1. Placement and wiring

- App `landingpage`. Models `ClinicPhotoTag` and `ClinicPhoto` in `models.py`; admin in `admin_gallery.py` imported at the end of `admin.py`; builder `landingpage/gallery.py` with `get_gallery_section(lang, ui)` (returns `None` when there are no active photos, so the section is omitted entirely rather than shown empty); migrations `00NN_gallery_schema` (generated) and `00NN+1_seed_gallery_tags` (data: the starter tags below).
- Templates: `partials/section_gallery.html`, `partials/gallery_photo.html`. Static: `static/css/gallery.css` (linked from `base.html` only when the section exists). CSS prefix `gl-`.
- Keep a `.container` child so the site-wide slide-up (`site.js`) still applies.
- Cache like Departments: raw rows cached 3600 s as `gallery_raw:<lang>`, cleared by a save/delete receiver on both models.
- Reuse: `imaging.make_ad_variants(...)` for variants (widths below), the slider from `static/js/slider.js` when there are more than three photos (see 5), image validators pattern from `Department` (`validate_department_image`) generalised or copied with its own constants.

## 2. Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (proposed) | Used in |
|---|---|---|---|
| gl_eyebrow | Your clinic experience | تجربتك في العيادة | section |
| gl_heading | A welcoming space for care. | مساحة مرحّبة للرعاية. | section (H2) |
| gl_subtitle | Take a look inside {clinic} in {city}: a calm reception, a modern laboratory and a pharmacy under one roof. | ألقِ نظرة داخل {clinic} في {city}: استقبال هادئ ومختبر حديث وصيدلية تحت سقف واحد. | section |
| gl_slider_label | Clinic photos | صور العيادة | list `aria-label` |
| gl_view_all / gl_show_less | View all photos / Show less | عرض كل الصور / عرض أقل | button (only when more than 3 photos) |
| gl_prev / gl_next | Previous photos / Next photos | الصور السابقة / الصور التالية | arrows (only when more than 3 photos) |
| gl_position | Showing photos {from} to {to} of {total} | عرض الصور {from} إلى {to} من {total} | live region |
| gl_open_aria | View larger photo: {tag} | عرض الصورة بحجم أكبر: {tag} | photo button (if lightbox, see 6) |

`{clinic}` and `{city}` come from `SITE`; the subtitle sentence assumes the photos shown are reception, laboratory and pharmacy, so it is a **draft** (the tags are editable, the subtitle is not). Q3 asks whether the heading and subtitle should be admin-editable.

## 3. Data model

### ClinicPhotoTag (the label shown on the photo)

| Field | Type | Notes |
|---|---|---|
| name_en | CharField(60) | Required. E.g. "Reception". |
| name_ar | CharField(60) | Required. E.g. "الاستقبال". |
| slug | SlugField unique | Auto from the English name, editable; for a later filter or page. |
| sort_order | PositiveIntegerField | Admin ordering. |
| is_active | Boolean (default True) | Inactive tags are hidden from the tag dropdown; photos already using one keep it. |

Starter tags seeded: Clinic environment, Reception, Waiting area, Consultation room, Laboratory, Pharmacy, Opticals, Dental clinic, Treatment room, Building exterior (Arabic drafts for review). Delete is blocked while photos use the tag (`PROTECT`).

### ClinicPhoto

| Field | Type | Notes |
|---|---|---|
| image | ImageField (`gallery/originals/`) | Required. PNG, JPEG or WEBP, 3 MB max, at least 1200 px wide, landscape (width at least height). Validated in the model (works from the admin and shell). |
| tag | FK ClinicPhotoTag (PROTECT) | Required. Shown as the caption pill. |
| title_en / title_ar | CharField(120), optional | Longer description, used for the larger view caption and as fallback alt (not on the card pill). |
| alt_en | CharField(160) | Required (image accessibility and image SEO). Describe the photo, e.g. "Reception desk with staff welcoming patients at Safa Makkah Polyclinic 2 in Riyadh". |
| alt_ar | CharField(160) | Required when the Arabic page is shown. |
| featured | Boolean (default False) | Featured photos render with the wider card; if none is marked, the first photo by order is wide (as in the reference). |
| sort_order | PositiveIntegerField | Lower first. |
| is_active | Boolean (default True) | Inactive photos are hidden but kept. |
| created_at / updated_at | DateTime | Auto. |

Model behaviour (same pattern as `Department.image`):
- On save, build web variants with `imaging.make_ad_variants(image, base_name, (640, 1280))` as webp + jpg. Stored under `gallery/<slug-or-id>-<width>.webp|.jpg`. A method `image_urls()` returns the small/large URLs for `srcset`.
- Replacing or clearing the image, or deleting the photo, removes old variant files (and the original) from storage.
- The original is stored but never served directly.
- Photo has no slug (nothing links to a photo page).

## 4. Admin

- `ClinicPhotoTag`: list name_en, name_ar, photo count, sort_order, is_active; `list_editable` sort_order/is_active; prepopulated slug.
- `ClinicPhoto`: list shows a 60 px thumbnail, tag, alt_en, featured, is_active, sort_order; filter by tag and is_active; `list_editable` sort_order/is_active/featured; search alt_en/title_en. Add form: image, tag, alt EN/AR, optional titles, ordering. Image preview and help text ("Landscape photo, at least 1200 px wide, up to 3 MB. Do not include identifiable patients without their written consent").
- **Bulk upload** (nice to have, Q4): an admin action page where staff pick several files at once and a tag for the batch; alt text defaults to the tag name until edited. Not required for the first version.
- Delete for superusers only (as in the Department admin).

## 5. Visual design and layout

CSS variables on `.gl-section`:

```
--gl-bg: #f3f9f8;  --gl-ink: #0e3550;  --gl-muted: #4f6b73;  --gl-accent: #0b7f70;
--gl-radius: 22px;  --gl-pill-bg: #fffaf0;
```

- Section padding about 6rem; background very pale mint/white (reference). Eyebrow, H2 and subtitle styled exactly like the Departments section (`dp-` eyebrow with accent dash, `clamp(2.2rem, 4.6vw, 3.6rem)` H2, letter-spacing -0.03em; Arabic: no uppercase, letter-spacing 0, line-height 1.3). Q5: share these three rules instead of copying them.
- Photo row: CSS grid `grid-template-columns: 1.5fr 1fr 1fr`, gap 16 to 18 px, all cards the same fixed height (about 225 px at 1400 px wide, `aspect-ratio` on smaller screens) with `object-fit: cover`; radius 22px; no border. The wide card is the featured/first photo.
- **Tag pill**: absolutely positioned bottom-start corner (`inset-inline-start: 14px; inset-block-end: 14px`), white-cream background, navy text, weight 600, radius 14px, padding about 10px 16px, subtle shadow; text is the tag name in the page language (single line, ellipsis if too long). In Arabic it sits bottom-right (logical properties, no mirroring hacks).
- Photo: `<picture>` with webp then jpg `srcset` (640/1280), `sizes` matching the grid, `width`/`height` set to stop layout shift, `loading="lazy"` and `decoding="async"` (the section is below the fold), `alt` from `alt_en`/`alt_ar`.
- Hover (always on; the site ignores OS reduced-motion): image scales 1.03 over 300 ms inside the rounded clip; pill unchanged.
- **More than three photos**: the row becomes the shared slider (`slider.js`, `data-slider`, no autoplay) with arrows and a "View all photos" pill that opens the full grid, exactly like Departments. With three photos or fewer: no arrows or button, three static cards (one photo: full width; two photos: 1.5fr/1fr).
- Responsive: at 992 px and below, two columns (first photo spans both columns); at 576 px and below, one column with a 4:3 aspect ratio, or a horizontal swipe row when slider mode is on. Pills never overflow (max-width calc(100% - 28px)).

## 6. Behaviour

- Photos are not links by default. Optional lightbox (Q6): clicking a photo opens a larger view (1280 px variant) with the tag and title as caption, Esc/close button/arrow keys, focus trap, focus returned to the photo; reuse the modal pattern from `packages.js`. If not built, the photo is a plain image and `gl_open_aria` is unused.
- Empty state: no active photos, or a database error, means the section is omitted (no heading, no empty box). A photo whose file is missing on disk is skipped with a log warning, not a broken image.
- Order: `sort_order`, then `-created_at`; featured photo first in the row when set.
- Caching/invalidation as in section 1; media served from `MEDIA_URL` in dev, by the web server in production.

## 7. SEO

- The H2 "A welcoming space for care." is generic; the alt texts carry the keywords ("reception", "laboratory", "pharmacy", "Riyadh", clinic name). Alt text is required, so every photo has some.
- Good file names: variants named from the tag slug plus the id (`reception-12-1280.webp`), not camera names.
- `ImageObject` entries for the photos may be added to the page JSON-LD (`image` array on the `MedicalClinic`/`MedicalBusiness` node) using the large variant URL (Q7). Photos must show the real clinic (not stock) for this to be honest; the old "illustrative" placeholder images must be removed before launch.
- Add the large variants to `sitemap` image entries only if the site already uses an image sitemap (it does not today; skip).
- No layout shift: explicit `width`/`height`/`aspect-ratio`. Lazy loading on all photos (none is in the first viewport).

## 8. Accessibility

- Section `aria-labelledby` points to the H2; photos are an unordered list (`ul`/`li`) so screen readers announce "list, N items".
- The pill is real text visible to everyone; it repeats the tag and is not hidden from assistive tech, so each `alt` should describe the photo without simply repeating the tag.
- Slider mode: buttons with `aria-label`s from `UI`, live region `gl_position`, keyboard left/right arrows, visible focus rings (same behaviour as Departments).
- Contrast: pill text on its cream background at least 4.5:1; a pill never relies on the photo behind it for contrast.
- Arabic: `dir="rtl"` via the page; arrows and pill positions mirror by logical properties.

## 9. Privacy and content rules

- Photos showing staff or patients need their consent; staff should avoid recognisable patients. Spec adds a help text in the admin (section 4); no technical enforcement.
- The reference screenshot's images are illustrative; replace with real photos before publishing. The seeded tags exist but **no photos are seeded** (the section stays hidden until the first photo is added). Q8 asks whether to ship the three reference photos as a temporary seed.

## 10. Tests (when implemented)

- Model: required fields; image validator (type, size, width, orientation); variants created on save; old files removed on replace, clear, delete; tag `PROTECT`; slug auto and unique; `image_urls()`.
- Builder: returns `None` with no active photos; inactive photos and tags hidden from the list as specified; featured first; both languages (alt, tag name); cache cleared on save/delete of a photo or tag; missing file skipped.
- Page: section present on `/` and `/ar/` when photos exist, absent when none; heading text; pill text in each language; no "TODO" or "Makkah" as place in section HTML; old About section and static reception image gone; `#about` anchor exists.
- Admin: add photo with a tag; list thumbnails; non-superuser cannot delete.
- Browser (headless Chrome, EN/AR at 1400/800/375): grid proportions, pill position, no horizontal overflow, slider mode with more than three photos, no console errors.

## 11. Acceptance criteria

1. Staff can upload a clinic photo, pick a tag (or add one), enter alt text in English and Arabic, and see it on the home page after saving, with no code change.
2. The section matches the reference: eyebrow, large heading, subtitle, a row with a wider first photo, rounded corners, caption pill with the tag at the bottom-start of each photo.
3. Tags are reusable; renaming a tag updates every photo that uses it.
4. Works in English and Arabic (pill and alt in the right language, layout mirrored).
5. With no active photos the section does not appear; the About section is gone and there are no TODO/placeholder texts left in this area.
6. Images are lazy loaded, responsive (`srcset`), sized to avoid layout shift, and old files are cleaned up on replace/delete.
7. More than three photos give the slider with "View all photos"; three or fewer show static cards.
8. Existing tests still pass; new tests cover the points in section 10.

## 12. Open questions (defaults used if unanswered)

- **Q1** Keep any About copy? Default: no, short subtitle only; the 150-word story can be added to the subtitle or a later page.
- **Q2** One tag per photo or several? Default: one (a pill with one label, as in the reference).
- **Q3** Should heading, eyebrow and subtitle be editable in the admin? Default: no, hard-coded in `UI` like the other sections.
- **Q4** Bulk upload of many photos at once? Default: not in the first version.
- **Q5** Share the eyebrow/H2/subtitle CSS with Departments? Default: yes, a small shared stylesheet rule set.
- **Q6** Lightbox for larger view? Default: not in the first version.
- **Q7** Add `ImageObject`s to the JSON-LD? Default: yes once real photos exist.
- **Q8** Seed the three reference photos temporarily? Default: no; the section stays hidden until real photos are uploaded.
- **Q9** Maximum number of photos? Default: no hard limit; the slider handles many; recommend 6 to 12 for page weight.

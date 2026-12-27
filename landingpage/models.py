from types import SimpleNamespace

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

import re
from datetime import time as dtime

from django.utils.text import slugify

from . import imaging, schedule
from .whatsapp import normalize_whatsapp

# Upload field -> (file suffix, kind, generated width in px, expected width/height ratio or None)
VARIANT_FIELDS = {
    'desktop_image': ('', 'desktop', 1600, 1600 / 602),
    'mobile_image': ('', 'mobile', 768, 768 / 922),
    'desktop_image_ar': ('-ar', 'desktop', 1600, 1600 / 602),
    'mobile_image_ar': ('-ar', 'mobile', 768, None),  # Arabic mobile artwork has its own ratio
}
RATIO_TOLERANCE = 0.02


class PageSeo(models.Model):
    key = models.SlugField(unique=True, help_text='Internal name, e.g. "home". The home page uses "home".')
    path = models.CharField(max_length=200, default='/', help_text='URL path, e.g. "/".')
    title = models.CharField(max_length=120, help_text='Browser/search title. Aim for 60 characters or fewer.')
    description = models.CharField(max_length=300, help_text='Meta description. Aim for 160 characters or fewer.')
    h1 = models.CharField('H1 (hidden)', max_length=200)
    title_ar = models.CharField(max_length=120, blank=True)
    description_ar = models.CharField(max_length=300, blank=True)
    h1_ar = models.CharField('H1 (Arabic)', max_length=200, blank=True)
    robots = models.CharField(max_length=40, default='index,follow')
    is_published = models.BooleanField(default=True, help_text='Unpublished pages are left out of the sitemap.')

    class Meta:
        ordering = ['key']
        verbose_name = 'page SEO'
        verbose_name_plural = 'page SEO'

    def __str__(self):
        return f'{self.key} ({self.path})'


class Slide(models.Model):
    page = models.ForeignKey(PageSeo, on_delete=models.CASCADE, related_name='slides')
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True)
    slug = models.SlugField(unique=True, help_text='Names the generated files, e.g. "family-healthcare-makkah". Keep it descriptive for SEO.')
    alt = models.CharField(max_length=300, help_text='Describe the text in the image: it is the alt text and the slide label.')
    alt_ar = models.CharField(max_length=300, blank=True)
    desktop_image = models.ImageField(upload_to='carousel/originals/', help_text='About 1600 x 602.')
    mobile_image = models.ImageField(upload_to='carousel/originals/', help_text='About 768 x 922.')
    desktop_image_ar = models.ImageField(upload_to='carousel/originals/', blank=True)
    mobile_image_ar = models.ImageField(upload_to='carousel/originals/', blank=True)

    class Meta:
        ordering = ['page', 'order', 'id']

    def __str__(self):
        return self.slug

    @staticmethod
    def _stem(slug, suffix, kind):
        return settings.MEDIA_ROOT / 'carousel' / f'{slug}{suffix}-{kind}'

    def _urls(self, suffix, kind):
        base = f'{settings.MEDIA_URL}carousel/{self.slug}{suffix}-{kind}'
        return SimpleNamespace(**{ext: f'{base}.{ext}' for ext in imaging.FORMATS})

    # Template access: slide.desktop.avif, slide.mobile.jpg, ...
    @property
    def desktop(self):
        return self._urls('', 'desktop')

    @property
    def mobile(self):
        return self._urls('', 'mobile')

    @property
    def desktop_ar(self):
        return self._urls('-ar', 'desktop')

    @property
    def mobile_ar(self):
        return self._urls('-ar', 'mobile')

    def clean(self):
        errors = {}
        for field, (_, _, _, ratio) in VARIANT_FIELDS.items():
            f = getattr(self, field)
            if not f or not ratio:
                continue
            width, height = get_image_dimensions(f)
            if width and abs(width / height - ratio) / ratio > RATIO_TOLERANCE:
                errors[field] = f'Wrong shape ({width} x {height}). Expected a width/height ratio of about {ratio:.2f}.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        old = Slide.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        if old and old.slug != self.slug:
            self._remove_variants(old.slug)
        for field, (suffix, kind, width, _) in VARIANT_FIELDS.items():
            f = getattr(self, field)
            stem = self._stem(self.slug, suffix, kind)
            if not f:
                imaging.remove_variants(stem)
                continue
            changed = old is None or getattr(old, field).name != f.name or old.slug != self.slug
            if changed or not imaging.variants_exist(stem):
                imaging.make_variants(f.path, stem, width)

    @classmethod
    def _remove_variants(cls, slug):
        for suffix, kind, _, _ in VARIANT_FIELDS.values():
            imaging.remove_variants(cls._stem(slug, suffix, kind))


@receiver(post_delete, sender=Slide)
def _delete_slide_files(sender, instance, **kwargs):
    sender._remove_variants(instance.slug)


class InfoSlot(models.Model):
    """One slot of the info strip under the carousel. Headings are fixed in code (see views.UI)."""
    PACKAGES, HOURS, LOCATION, PHONE, WHATSAPP, EMAIL = 'packages', 'hours', 'location', 'phone', 'whatsapp', 'email'
    KEY_CHOICES = [(PACKAGES, 'Offer packages'), (HOURS, 'Opening hours'), (LOCATION, 'Location'),
                   (PHONE, 'Phone'), (WHATSAPP, 'WhatsApp'), (EMAIL, 'Email')]
    NEEDS_VALUE = (HOURS, LOCATION, PHONE, WHATSAPP, EMAIL)

    key = models.CharField(max_length=20, unique=True, choices=KEY_CHOICES)
    is_enabled = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first.')
    value = models.CharField(
        max_length=300, blank=True,
        help_text='The text shown under the heading. Phone: type the numbers as normal text, '
                  'separated by " · " (links are made automatically). WhatsApp: one number with country code; '
                  'it is also the default number for the "Choose your service" buttons. Email: the address.')
    value_ar = models.CharField('value (Arabic)', max_length=300, blank=True,
                                help_text='Optional. Leave blank for phone and email. Digits are shown as Arabic-Indic automatically.')
    link_href = models.CharField('link', max_length=300, blank=True,
                                 help_text='Location: an optional https:// maps link around the text. Phone: an optional tel: link (tel:+966566331262) for the first number. '
                                            'Email: an optional mailto: link. WhatsApp: an optional https://wa.me/ link. Leave blank to make it from the value.')

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.get_key_display()

    def clean(self):
        errors = {}
        if self.key in self.NEEDS_VALUE and not self.value.strip():
            errors['value'] = 'A value is required for this slot.'
        if self.key == self.EMAIL and self.value and '@' not in self.value:
            errors['value'] = 'Enter a valid email address.'
        if self.key == self.WHATSAPP and self.value.strip():
            try:
                normalize_whatsapp(self.value)
            except ValidationError as e:
                errors['value'] = e.messages
        link = self.link_href.strip()
        if link:
            if self.key == self.LOCATION:
                if not link.startswith('https://'):
                    errors['link_href'] = 'The location link must start with https://'
            elif self.key == self.PHONE:
                if not re.fullmatch(r'tel:\+\d{8,15}', link):
                    errors['link_href'] = 'The phone link must look like tel:+966566331262 (digits only after the +).'
            elif self.key == self.EMAIL:
                if not re.fullmatch(r'mailto:[^\s@?]+@[^\s@?]+(\?\S*)?', link):
                    errors['link_href'] = 'The email link must look like mailto:info@example.com'
            elif self.key == self.WHATSAPP:
                if not re.fullmatch(r'https://wa\.me/\d{8,15}(\?\S*)?', link):
                    errors['link_href'] = 'The WhatsApp link must look like https://wa.me/966566331262'
            else:
                errors['link_href'] = 'The packages slot cannot have a link.'
        if errors:
            raise ValidationError(errors)


@receiver([post_save, post_delete], sender=InfoSlot)
def _clear_info_strip_cache(sender, **kwargs):
    cache.delete_many([f'info_strip:{lang}' for lang in ('en', 'ar')])


SECTION_CACHE_KEYS = [f'service_section:{lang}' for lang in ('en', 'ar')]


def validate_enquiry_message(text):
    """Only the {service} placeholder, one line, no links."""
    if re.search(r'https?://', text, re.I):
        raise ValidationError('Do not put links in the message.')
    if re.search(r'[\r\n\t]', text):
        raise ValidationError('Keep the message on one line.')
    if '{' in text.replace('{service}', '') or '}' in text.replace('{service}', ''):
        raise ValidationError('Only the {service} placeholder is supported.')


class ServiceEnquiryItem(models.Model):
    """One button of the "Choose your service" section; opens a WhatsApp enquiry."""
    name_en = models.CharField('name (English)', max_length=80)
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True)
    whatsapp_number = models.CharField(
        max_length=15, blank=True,
        help_text="Leave blank to use the clinic's phone number from the Info strip (Phone slot). Include the country code.")
    message_en = models.CharField('message (English)', max_length=300, blank=True,
                                  validators=[validate_enquiry_message],
                                  help_text='Optional. Use {service} for the service name. '
                                            'Blank uses "Hello, I would like to enquire about {service}."')
    message_ar = models.CharField('message (Arabic)', max_length=300, blank=True,
                                  validators=[validate_enquiry_message],
                                  help_text='Optional. Use {service} for the service name.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True, help_text='Untick to hide without deleting.')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    def effective_whatsapp_number(self, default):
        """The one place that decides which number a button uses: own, else the clinic default, else None."""
        return self.whatsapp_number or default or None

    def clean(self):
        errors = {}
        if self.is_active and not self.name_ar.strip():
            errors['name_ar'] = 'The Arabic name is required for an active service.'
        try:
            self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        except ValidationError as e:
            errors['whatsapp_number'] = e.messages
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        super().save(*args, **kwargs)


@receiver([post_save, post_delete], sender=InfoSlot)  # the WhatsApp slot is the default number
@receiver([post_save, post_delete], sender=ServiceEnquiryItem)
def _clear_service_section_cache(sender, **kwargs):
    cache.delete_many(SECTION_CACHE_KEYS)


# ---------------------------------------------------------------------------------------------
# Our Doctors: departments, doctors and their schedules (see landingpage/schedule.py)
# ---------------------------------------------------------------------------------------------
DOCTORS_CACHE_KEYS = [f'doctors_raw:{lang}' for lang in ('en', 'ar')]
DOCTOR_PHOTO_WIDTHS = (480, 800)
WEEKDAY_CHOICES = [(0, 'Monday'), (1, 'Tuesday'), (2, 'Wednesday'), (3, 'Thursday'),
                   (4, 'Friday'), (5, 'Saturday'), (6, 'Sunday')]
PHOTO_RATIO = 0.8
PHOTO_RATIO_TOLERANCE = 0.05
PHOTO_MIN_SIZE = (800, 1000)
PHOTO_MAX_BYTES = 5 * 1024 * 1024


def validate_doctor_photo(f):
    if f.size > PHOTO_MAX_BYTES:
        raise ValidationError('The photo is larger than 5 MB.')
    width, height = get_image_dimensions(f)
    if not width:
        return
    if width < PHOTO_MIN_SIZE[0] or height < PHOTO_MIN_SIZE[1]:
        raise ValidationError(f'The photo is too small ({width} x {height}). Minimum {PHOTO_MIN_SIZE[0]} x {PHOTO_MIN_SIZE[1]}.')
    if abs(width / height - PHOTO_RATIO) > PHOTO_RATIO_TOLERANCE:
        raise ValidationError(f'Wrong shape ({width} x {height}). Use a portrait photo with a 4:5 ratio, ideally 1200 x 1500.')


DEPARTMENTS_CACHE_KEYS = [f'departments_raw:{lang}' for lang in ('en', 'ar')]
DEPARTMENT_IMAGE_WIDTHS = (800, 1600)
DEPARTMENT_IMAGE_MAX_BYTES = 2 * 1024 * 1024
DEPARTMENT_IMAGE_MIN_WIDTH = 1200
DEPARTMENT_ICONS = [
    ('heart', 'Heart'), ('sparkle', 'Sparkle'), ('person-hand', 'Person with raised hand'),
    ('stethoscope', 'Stethoscope'), ('tooth', 'Tooth'), ('baby', 'Baby'), ('skin', 'Skin / droplet'),
    ('pregnancy', 'Pregnancy'), ('flask', 'Laboratory flask'), ('xray', 'X-ray'), ('pill', 'Pharmacy pill'),
    ('eye', 'Eye / optical'), ('certificate', 'Certificate'), ('ambulance', 'Ambulance'), ('calendar', 'Calendar'),
]
DEPARTMENT_ACCENTS = [
    ('green', 'Green'), ('blue', 'Blue'), ('orange', 'Orange'),
    ('purple', 'Purple'), ('rose', 'Rose'), ('teal', 'Teal'),
]
DEPARTMENT_ACCENT_ORDER = [k for k, _ in DEPARTMENT_ACCENTS]


def validate_department_image(f):
    from PIL import Image, UnidentifiedImageError
    if f.size > DEPARTMENT_IMAGE_MAX_BYTES:
        raise ValidationError('The image is larger than 2 MB.')
    try:
        f.seek(0)
        with Image.open(f) as im:
            fmt, size = im.format, im.size
        f.seek(0)
    except (UnidentifiedImageError, OSError):
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if fmt not in ('PNG', 'JPEG', 'WEBP'):
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if size[0] < DEPARTMENT_IMAGE_MIN_WIDTH:
        raise ValidationError(f'The image is too narrow ({size[0]} px). Minimum width {DEPARTMENT_IMAGE_MIN_WIDTH} px.')


def validate_sub_description(text):
    if len(text) > 8000:
        raise ValidationError('Keep the sub description under 8000 characters.')


class Department(models.Model):
    """A medical department. Used by the Doctors filter chips and by the home page "Our Medical Services" cards."""
    name_en = models.CharField('name (English)', max_length=80)
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True)
    slug = models.SlugField(unique=True, blank=True, help_text='Used by the filter chips and the future department page link. Filled in from the English name.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True, help_text='Inactive departments get no filter chip; their doctors still show under "All".')

    show_in_services = models.BooleanField('show in Our Medical Services', default=True,
                                           help_text='Untick to keep the department for the Doctors filter only (no card on the home page).')
    main_description_en = models.CharField('main description (English)', max_length=200, blank=True,
                                           help_text='Shown on the card. One or two short sentences.')
    main_description_ar = models.CharField('main description (Arabic)', max_length=200, blank=True,
                                           help_text='Shown on the card. Required for departments shown in Our Medical Services.')
    sub_description_en = models.TextField('sub description (English)', blank=True, validators=[validate_sub_description],
                                          help_text='Not shown on the website yet. Separate paragraphs with a blank line.')
    sub_description_ar = models.TextField('sub description (Arabic)', blank=True, validators=[validate_sub_description],
                                          help_text='Not shown on the website yet. Separate paragraphs with a blank line.')
    icon = models.CharField(max_length=20, choices=DEPARTMENT_ICONS, default='heart')
    accent = models.CharField('card colour', max_length=10, choices=DEPARTMENT_ACCENTS, blank=True,
                              help_text='Blank picks a colour by position.')
    whatsapp_number = models.CharField(max_length=15, blank=True,
                                       help_text="Used by the department page later. Leave blank to use the clinic's number from the Info strip. Include the country code.")
    image = models.ImageField(upload_to='departments/originals/', blank=True, validators=[validate_department_image],
                              help_text='Not shown on the website yet (for the department page). PNG, JPG or WebP, at least 1200 px wide, up to 2 MB.')
    image_alt_en = models.CharField('image alt text (English)', max_length=160, blank=True)
    image_alt_ar = models.CharField('image alt text (Arabic)', max_length=160, blank=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    def clean(self):
        errors = {}
        if self.show_in_services:
            if not (self.name_ar or '').strip():
                errors['name_ar'] = 'The Arabic name is required for a department shown in Our Medical Services.'
            if not (self.main_description_en or '').strip():
                errors['main_description_en'] = 'The main description is required for a department shown in Our Medical Services.'
            if not (self.main_description_ar or '').strip():
                errors['main_description_ar'] = 'The Arabic main description is required for a department shown in Our Medical Services.'
        if self.image and not (self.image_alt_en or '').strip():
            errors['image_alt_en'] = 'Add the alt text that describes the image.'
        if (self.whatsapp_number or '').strip():
            try:
                self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
            except ValidationError as e:
                errors['whatsapp_number'] = e.messages
        if errors:
            raise ValidationError(errors)

    def _unique_slug(self):
        base = slugify(self.name_en)[:80] or 'department'
        slug, n = base, 2
        while Department.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug

    def image_stem(self, slug=None):
        return str(settings.MEDIA_ROOT / 'departments' / (slug or self.slug))

    def image_urls(self):
        """URLs of the generated sizes for the future department page, or None without an image."""
        if not self.image:
            return None
        base = f'{settings.MEDIA_URL}departments/{self.slug}'
        small, large = DEPARTMENT_IMAGE_WIDTHS
        return {'webp_small': f'{base}-{small}.webp', 'jpg_small': f'{base}-{small}.jpg',
                'webp_large': f'{base}-{large}.webp', 'jpg_large': f'{base}-{large}.jpg'}

    def sub_paragraphs(self, lang='en'):
        text = (lang == 'ar' and self.sub_description_ar) or self.sub_description_en or ''
        return [' '.join(p.split()) for p in re.split(r'\n\s*\n', text.replace('\r\n', '\n')) if p.strip()]

    def save(self, *args, **kwargs):
        old = Department.objects.filter(pk=self.pk).first() if self.pk else None
        if not self.slug:
            self.slug = self._unique_slug()
        self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        super().save(*args, **kwargs)
        if old and old.image and (old.slug != self.slug or old.image.name != self.image.name or not self.image):
            for w in DEPARTMENT_IMAGE_WIDTHS:
                imaging.remove_variants(f'{self.image_stem(old.slug)}-{w}', imaging.AD_FORMATS)
        if not self.image:
            return
        stems = [f'{self.image_stem()}-{w}' for w in DEPARTMENT_IMAGE_WIDTHS]
        changed = old is None or old.image.name != self.image.name or old.slug != self.slug
        if changed or not all(imaging.variants_exist(st, imaging.AD_FORMATS) for st in stems):
            imaging.make_ad_variants(self.image.path, self.image_stem(), DEPARTMENT_IMAGE_WIDTHS)


@receiver(post_delete, sender=Department)
def _delete_department_files(sender, instance, **kwargs):
    if instance.image:
        for w in DEPARTMENT_IMAGE_WIDTHS:
            imaging.remove_variants(f'{instance.image_stem()}-{w}', imaging.AD_FORMATS)


# --- Clinic gallery ("Your clinic experience"; replaces the About section) ---
GALLERY_CACHE_KEYS = [f'gallery_raw:{lang}' for lang in ('en', 'ar')]
GALLERY_IMAGE_WIDTHS = (640, 1280)
GALLERY_IMAGE_MAX_BYTES = 3 * 1024 * 1024
GALLERY_IMAGE_MIN_WIDTH = 1200


def validate_gallery_image(f):
    from PIL import Image, UnidentifiedImageError
    if f.size > GALLERY_IMAGE_MAX_BYTES:
        raise ValidationError('The photo is larger than 3 MB.')
    try:
        f.seek(0)
        with Image.open(f) as im:
            fmt, size = im.format, im.size
        f.seek(0)
    except (UnidentifiedImageError, OSError):
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if fmt not in ('PNG', 'JPEG', 'WEBP'):
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if size[0] < GALLERY_IMAGE_MIN_WIDTH:
        raise ValidationError(f'The photo is too narrow ({size[0]} px). Minimum width {GALLERY_IMAGE_MIN_WIDTH} px.')
    if size[0] < size[1]:
        raise ValidationError(f'Use a landscape photo (wider than tall); this one is {size[0]} x {size[1]}.')


class ClinicPhotoTag(models.Model):
    """The short label shown on a clinic photo (Reception, Laboratory, ...). Reusable across photos."""
    name_en = models.CharField('name (English)', max_length=60)
    name_ar = models.CharField('name (Arabic)', max_length=60)
    slug = models.SlugField(unique=True, blank=True, help_text='Filled in from the English name.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first in lists.')
    is_active = models.BooleanField(default=True, help_text='Inactive tags are hidden from the tag list; photos already using one keep showing.')

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    def _unique_slug(self):
        base = slugify(self.name_en)[:50] or 'tag'
        slug, n = base, 2
        while ClinicPhotoTag.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        super().save(*args, **kwargs)


class ClinicPhoto(models.Model):
    image = models.ImageField(upload_to='gallery/originals/', validators=[validate_gallery_image],
                              help_text='Landscape photo, PNG, JPG or WebP, at least 1200 px wide, up to 3 MB. '
                                        'Do not show identifiable patients without their written consent.')
    tag = models.ForeignKey(ClinicPhotoTag, on_delete=models.PROTECT, related_name='photos',
                            help_text='The label shown on the photo, e.g. Reception.')
    title_en = models.CharField('title (English)', max_length=120, blank=True)
    title_ar = models.CharField('title (Arabic)', max_length=120, blank=True)
    alt_en = models.CharField('alt text (English)', max_length=160,
                              help_text='Describe the photo for people who cannot see it, e.g. "Reception desk with staff welcoming patients".')
    alt_ar = models.CharField('alt text (Arabic)', max_length=160, blank=True)
    featured = models.BooleanField(default=False, help_text='Shown first and wider. Without one, the first photo is the wide one.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', '-created_at']

    def __str__(self):
        return f'{self.tag} - {self.alt_en[:40]}'

    def clean(self):
        if self.is_active and not (self.alt_ar or '').strip():
            raise ValidationError({'alt_ar': 'The Arabic alt text is required for a photo shown on the website.'})

    def image_stem(self, tag_slug=None):
        return str(settings.MEDIA_ROOT / 'gallery' / f'{tag_slug or self.tag.slug}-{self.pk}')

    def image_urls(self):
        """URLs of the generated sizes, or None without an image."""
        if not self.image or not self.pk:
            return None
        base = f'{settings.MEDIA_URL}gallery/{self.tag.slug}-{self.pk}'
        small, large = GALLERY_IMAGE_WIDTHS
        return {'webp_small': f'{base}-{small}.webp', 'jpg_small': f'{base}-{small}.jpg',
                'webp_large': f'{base}-{large}.webp', 'jpg_large': f'{base}-{large}.jpg'}

    def _remove_variants(self, tag_slug):
        for w in GALLERY_IMAGE_WIDTHS:
            imaging.remove_variants(f'{self.image_stem(tag_slug)}-{w}', imaging.AD_FORMATS)

    def save(self, *args, **kwargs):
        old = ClinicPhoto.objects.select_related('tag').filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)   # the primary key is part of the file name
        if old and old.image and (old.tag.slug != self.tag.slug or old.image.name != self.image.name or not self.image):
            old._remove_variants(old.tag.slug)
            if old.image.name != self.image.name:
                old.image.storage.delete(old.image.name)   # the replaced original
        if not self.image:
            return
        stems = [f'{self.image_stem()}-{w}' for w in GALLERY_IMAGE_WIDTHS]
        changed = old is None or old.image.name != self.image.name or old.tag.slug != self.tag.slug
        if changed or not all(imaging.variants_exist(st, imaging.AD_FORMATS) for st in stems):
            imaging.make_ad_variants(self.image.path, self.image_stem(), GALLERY_IMAGE_WIDTHS)


@receiver(post_delete, sender=ClinicPhoto)
def _delete_gallery_files(sender, instance, **kwargs):
    if instance.image:
        instance._remove_variants(instance.tag.slug)
        try:
            instance.image.delete(save=False)
        except OSError:
            pass


@receiver([post_save, post_delete], sender=ClinicPhoto)
@receiver([post_save, post_delete], sender=ClinicPhotoTag)
def _clear_gallery_cache(sender, **kwargs):
    cache.delete_many(GALLERY_CACHE_KEYS)


class Doctor(models.Model):
    name_en = models.CharField('name (English)', max_length=100, help_text='Without "Dr."')
    name_ar = models.CharField('name (Arabic)', max_length=100, blank=True, help_text='Without the Arabic "Dr." prefix')
    slug = models.SlugField(unique=True, blank=True, help_text='Filled in from the English name, e.g. mohammed-kamal. Names the photo files and the future detail page URL.')
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name='doctors')
    speciality_en = models.CharField('speciality (English)', max_length=120, blank=True)
    speciality_ar = models.CharField('speciality (Arabic)', max_length=120, blank=True)
    qualification_en = models.CharField('qualification (English)', max_length=160, blank=True)
    qualification_ar = models.CharField('qualification (Arabic)', max_length=160, blank=True)
    display_note_en = models.CharField('card note (English)', max_length=160, blank=True,
                                       help_text='Optional line shown on the card, e.g. "Speaks English, Arabic and Urdu".')
    display_note_ar = models.CharField('card note (Arabic)', max_length=160, blank=True)
    is_published = models.BooleanField(default=False, help_text='Unpublished doctors appear nowhere on the site.')
    photo = models.ImageField(upload_to='doctors/originals/', blank=True, validators=[validate_doctor_photo],
                              help_text='Portrait, 4:5 ratio. Recommended 1200 x 1500 px, minimum 800 x 1000, up to 5 MB.')
    photo_alt_en = models.CharField('photo description (English)', max_length=150, blank=True,
                                    help_text='Blank uses "Dr. name, department".')
    photo_alt_ar = models.CharField('photo description (Arabic)', max_length=150, blank=True)
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    whatsapp_number = models.CharField(max_length=15, blank=True,
                                       help_text="Leave blank to use the clinic's WhatsApp number. Include the country code.")
    bio_en = models.TextField('biography (English)', blank=True, help_text='Detail page (later).')
    bio_ar = models.TextField('biography (Arabic)', blank=True)
    years_of_experience = models.PositiveSmallIntegerField(null=True, blank=True)
    languages_spoken = models.CharField(max_length=150, blank=True, help_text='e.g. English, Arabic, Urdu')
    registration_number = models.CharField(max_length=50, blank=True, help_text='Detail page only, shown if filled in.')
    meta_title_en = models.CharField(max_length=70, blank=True)
    meta_title_ar = models.CharField(max_length=70, blank=True)
    meta_description_en = models.CharField(max_length=160, blank=True)
    meta_description_ar = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    @staticmethod
    def _stem(slug, width):
        return settings.MEDIA_ROOT / 'doctors' / f'{slug}-{width}'

    def photo_urls(self):
        """{width: SimpleNamespace(avif, webp, jpg)} for the generated variants, or None without a photo."""
        if not self.photo:
            return None
        return {w: SimpleNamespace(**{ext: f'{settings.MEDIA_URL}doctors/{self.slug}-{w}.{ext}' for ext in imaging.FORMATS})
                for w in DOCTOR_PHOTO_WIDTHS}

    def clean(self):
        errors = {}
        if self.is_published:
            if not self.name_ar.strip():
                errors['name_ar'] = 'The Arabic name is required for a published doctor.'
            if self.qualification_en and not self.qualification_ar.strip():
                errors['qualification_ar'] = 'The Arabic qualification is required when the English one is set.'
        try:
            self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        except ValidationError as e:
            errors['whatsapp_number'] = e.messages
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name_en)
        self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        old = Doctor.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        if old and old.slug != self.slug:
            self._remove_variants(old.slug)
        if not self.photo:
            self._remove_variants(self.slug)
            return
        changed = old is None or old.photo.name != self.photo.name or old.slug != self.slug
        for width in DOCTOR_PHOTO_WIDTHS:
            stem = self._stem(self.slug, width)
            if changed or not imaging.variants_exist(stem):
                imaging.make_variants(self.photo.path, stem, width)

    @classmethod
    def _remove_variants(cls, slug):
        for width in DOCTOR_PHOTO_WIDTHS:
            imaging.remove_variants(cls._stem(slug, width))


@receiver(post_delete, sender=Doctor)
def _delete_doctor_files(sender, instance, **kwargs):
    sender._remove_variants(instance.slug)


class SchedulePeriod(models.Model):
    """A seasonal schedule window such as Ramadan. Doctors with slots in it use those slots inside the dates."""
    name_en = models.CharField('name (English)', max_length=80, help_text='e.g. Ramadan 1448')
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True)
    date_from = models.DateField()
    date_to = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['date_from']

    def __str__(self):
        return f'{self.name_en} ({self.date_from} to {self.date_to})'

    def clean(self):
        if self.date_from and self.date_to:
            if self.date_to < self.date_from:
                raise ValidationError({'date_to': 'The end date cannot be before the start date.'})
            if self.is_active:
                clash = SchedulePeriod.objects.filter(is_active=True, date_from__lte=self.date_to,
                                                      date_to__gte=self.date_from).exclude(pk=self.pk).first()
                if clash:
                    raise ValidationError(f'These dates overlap the active period "{clash.name_en}". Periods cannot overlap.')


class SlotBase(models.Model):
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True, help_text='Earlier than the start means the next day (overnight).')
    sort_order = models.PositiveSmallIntegerField(default=0, help_text='Orders the slots within a day.')

    class Meta:
        abstract = True

    def clean_times(self):
        if self.start_time is None or self.end_time is None:
            raise ValidationError('A working slot needs a start and an end time.')
        if self.start_time == self.end_time:
            raise ValidationError('A slot cannot start and end at the same time.')


class DoctorScheduleSlot(SlotBase):
    WORKING, OFF = 'working', 'off'
    TYPE_CHOICES = [(WORKING, 'Working'), (OFF, 'Off')]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='slots')
    period = models.ForeignKey(SchedulePeriod, null=True, blank=True, on_delete=models.CASCADE, related_name='slots',
                               help_text='Blank = the regular weekly schedule.')
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAY_CHOICES)
    slot_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=WORKING)
    note_en = models.CharField('note (English)', max_length=120, blank=True)
    note_ar = models.CharField('note (Arabic)', max_length=120, blank=True)

    class Meta:
        ordering = ['period_id', 'weekday', 'sort_order', 'start_time']
        verbose_name = 'schedule slot'

    def __str__(self):
        return f'{self.doctor} {self.get_weekday_display()} {self.slot_type}'

    def clean(self):
        if self.slot_type == self.OFF:
            self.start_time = self.end_time = None
        else:
            self.clean_times()


def check_slot_rows(rows):
    """Raise ValidationError for rows of (weekday, is_off, start, end); used by the admin formsets."""
    errors = schedule.validate_slots(rows)
    if errors:
        raise ValidationError(errors)


class ScheduleOverride(models.Model):
    OFF, CUSTOM = 'off', 'custom_hours'
    MODE_CHOICES = [(OFF, 'Off (not working)'), (CUSTOM, 'Custom hours')]

    date_from = models.DateField(help_text='First day. For one day, use the same date in both fields.')
    date_to = models.DateField()
    applies_to_all_doctors = models.BooleanField(default=False, help_text='Tick for a clinic-wide holiday; then no doctors need picking.')
    doctors = models.ManyToManyField(Doctor, blank=True, related_name='overrides')
    mode = models.CharField(max_length=15, choices=MODE_CHOICES, default=OFF)
    note_en = models.CharField('note (English)', max_length=120, blank=True, help_text='e.g. Eid holiday, On leave')
    note_ar = models.CharField('note (Arabic)', max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_from', '-id']
        verbose_name = 'schedule override'

    def __str__(self):
        span = str(self.date_from) if self.date_from == self.date_to else f'{self.date_from} to {self.date_to}'
        return f'{span}: {self.note_en or self.get_mode_display()}'

    def clean(self):
        if self.date_from and self.date_to and self.date_to < self.date_from:
            raise ValidationError({'date_to': 'The end date cannot be before the start date.'})


class ScheduleOverrideSlot(SlotBase):
    override = models.ForeignKey(ScheduleOverride, on_delete=models.CASCADE, related_name='slots')

    class Meta:
        ordering = ['sort_order', 'start_time']
        verbose_name = 'custom hours slot'

    def clean(self):
        self.clean_times()


class DoctorsSettings(models.Model):
    """Singleton: schedule-engine settings and the enquiry number of the Our Doctors section (its text is hard-coded)."""
    schedule_rollover = models.TimeField(
        default=dtime(0, 0),
        help_text='The day changes at this time instead of midnight. Set 04:00 in Ramadan so an overnight shift '
                  '(10 PM-2 AM) still shows as today until 4 AM. Normally leave 00:00. Allowed: 00:00 to 06:00.')
    week_starts_on = models.SmallIntegerField(choices=WEEKDAY_CHOICES, default=5, help_text='First day of the week in schedule tables.')
    enquiry_whatsapp = models.CharField('doctor enquiry WhatsApp number', max_length=30, blank=True, null=True,
                                        help_text='Opened by the Enquire button of doctors without their own number. '
                                                  'Leave blank to use the Info strip number.')

    class Meta:
        verbose_name = 'doctors settings'
        verbose_name_plural = 'doctors settings'

    def __str__(self):
        return 'Doctors settings'

    @classmethod
    def get_solo(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        errors = {}
        if self.schedule_rollover and self.schedule_rollover > dtime(6, 0):
            errors['schedule_rollover'] = 'Choose a time between 00:00 and 06:00.'
        try:
            self.enquiry_whatsapp = normalize_whatsapp(self.enquiry_whatsapp) or None
        except ValidationError as e:
            errors['enquiry_whatsapp'] = e.messages
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.pk = 1
        self.enquiry_whatsapp = normalize_whatsapp(self.enquiry_whatsapp) or None
        super().save(*args, **kwargs)


@receiver([post_save, post_delete], sender=InfoSlot)  # the WhatsApp slot is the default number
@receiver([post_save, post_delete], sender=Department)
@receiver([post_save, post_delete], sender=Doctor)
@receiver([post_save, post_delete], sender=SchedulePeriod)
@receiver([post_save, post_delete], sender=DoctorScheduleSlot)
@receiver([post_save, post_delete], sender=ScheduleOverride)
@receiver([post_save, post_delete], sender=ScheduleOverrideSlot)
@receiver([post_save, post_delete], sender=DoctorsSettings)
def _clear_doctors_cache(sender, **kwargs):
    cache.delete_many(DOCTORS_CACHE_KEYS)


@receiver([post_save, post_delete], sender=InfoSlot)  # the default WhatsApp number
@receiver([post_save, post_delete], sender=Department)
def _clear_departments_cache(sender, **kwargs):
    cache.delete_many(DEPARTMENTS_CACHE_KEYS)


@receiver(m2m_changed, sender=ScheduleOverride.doctors.through)
def _clear_doctors_cache_m2m(sender, **kwargs):
    cache.delete_many(DOCTORS_CACHE_KEYS)


INSURANCE_CACHE_KEYS = [f'insurance_section:{lang}' for lang in ('en', 'ar')]
LOGO_W, LOGO_H = 300, 150   # generated logo box (2x the 150 x 75 px shown on the tile)
LOGO_MIN_W, LOGO_MIN_H = 120, 60
LOGO_MAX_BYTES = 200 * 1024
LOGO_FORMATS = ('PNG', 'JPEG', 'WEBP')


def validate_insurance_logo(f):
    from PIL import Image, UnidentifiedImageError
    if f.size > LOGO_MAX_BYTES:
        raise ValidationError('The logo is larger than 200 KB.')
    try:
        f.seek(0)
        with Image.open(f) as im:
            fmt, size = im.format, im.size
        f.seek(0)
    except (UnidentifiedImageError, OSError):
        raise ValidationError('Upload a PNG, JPG or WebP image (SVG is not allowed).')
    if fmt not in LOGO_FORMATS:
        raise ValidationError('Upload a PNG, JPG or WebP image (SVG is not allowed).')
    if size[0] < LOGO_MIN_W or size[1] < LOGO_MIN_H:
        raise ValidationError(f'The logo is too small ({size[0]} x {size[1]}). Minimum {LOGO_MIN_W} x {LOGO_MIN_H}.')


class InsuranceProvider(models.Model):
    name_en = models.CharField('name (English)', max_length=80)
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True, help_text='Required while the provider is active.')
    logo = models.ImageField(upload_to='insurance/originals/', blank=True, validators=[validate_insurance_logo],
                             help_text='PNG, JPG or WebP up to 200 KB, at least 120 x 60 px, ideally wide (about 2:1) with a transparent '
                                       'background (300 x 150). Use only logos you are authorized to display.')
    logo_alt_en = models.CharField('logo alt text (English)', max_length=120, blank=True, help_text='Blank uses "<name> insurance logo".')
    logo_alt_ar = models.CharField('logo alt text (Arabic)', max_length=120, blank=True)
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True, help_text='Untick to hide the provider without deleting it.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    def _stem(self):
        return settings.MEDIA_ROOT / 'insurance' / f'{slugify(self.name_en) or "provider"}-{self.pk}-{LOGO_W}'

    def logo_urls(self):
        """{webp, png, width, height} of the generated logo, or None without a logo."""
        if not self.logo or not self.pk:
            return None
        base = f'{settings.MEDIA_URL}insurance/{slugify(self.name_en) or "provider"}-{self.pk}-{LOGO_W}'
        return {'webp': f'{base}.webp', 'png': f'{base}.png', 'width': LOGO_W, 'height': LOGO_H}

    def clean(self):
        if self.is_active and not self.name_ar.strip():
            raise ValidationError({'name_ar': 'The Arabic name is required for an active provider.'})

    def save(self, *args, **kwargs):
        old = InsuranceProvider.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        if old and old._stem() != self._stem():
            imaging.remove_variants(old._stem(), imaging.LOGO_FORMATS)
        if not self.logo:
            imaging.remove_variants(self._stem(), imaging.LOGO_FORMATS)
            return
        changed = old is None or old.logo.name != self.logo.name or old._stem() != self._stem()
        if changed or not imaging.variants_exist(self._stem(), imaging.LOGO_FORMATS):
            imaging.make_logo_variants(self.logo.path, self._stem(), LOGO_W, LOGO_H)


@receiver(post_delete, sender=InsuranceProvider)
def _delete_logo_files(sender, instance, **kwargs):
    imaging.remove_variants(instance._stem(), imaging.LOGO_FORMATS)


class InsuranceSettings(models.Model):
    """Singleton: the insurance contact numbers. Blank numbers use the Info strip ones."""
    whatsapp = models.CharField('WhatsApp number', max_length=30, blank=True, null=True,
                                help_text='Opened by "Enquire on WhatsApp". Leave blank to use the Info strip WhatsApp number.')
    phone = models.CharField('phone number', max_length=30, blank=True, null=True,
                             help_text='Dialled by "Call". Leave blank to use the Info strip phone number.')

    class Meta:
        verbose_name = 'insurance settings'
        verbose_name_plural = 'insurance settings'

    def __str__(self):
        return 'Insurance settings'

    @classmethod
    def get_solo(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        from .infostrip import tel_href  # infostrip imports this module
        errors = {}
        try:
            self.whatsapp = normalize_whatsapp(self.whatsapp) or None
        except ValidationError as e:
            errors['whatsapp'] = e.messages
        if (self.phone or '').strip():
            if not tel_href(self.phone.strip()):
                errors['phone'] = 'Enter a phone number with the country code, e.g. +966 56 633 1262.'
            else:
                self.phone = self.phone.strip()
        else:
            self.phone = None
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.pk = 1
        self.whatsapp = normalize_whatsapp(self.whatsapp) or None
        self.phone = (self.phone or '').strip() or None
        super().save(*args, **kwargs)


@receiver([post_save, post_delete], sender=InfoSlot)  # the Info strip numbers are the fallbacks
@receiver([post_save, post_delete], sender=InsuranceProvider)
@receiver([post_save, post_delete], sender=InsuranceSettings)
def _clear_insurance_cache(sender, **kwargs):
    cache.delete_many(INSURANCE_CACHE_KEYS)


PACKAGES_CACHE_KEYS = [f'packages_raw:{lang}' for lang in ('en', 'ar')]
AD_WIDTHS = (640, 1200)
AD_MAX_BYTES = 2 * 1024 * 1024
AD_MIN_WIDTH = 800


def validate_package_ad(f):
    from PIL import Image, UnidentifiedImageError
    if f.size > AD_MAX_BYTES:
        raise ValidationError('The image is larger than 2 MB.')
    try:
        f.seek(0)
        with Image.open(f) as im:
            fmt, size = im.format, im.size
        f.seek(0)
    except (UnidentifiedImageError, OSError):
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if fmt not in LOGO_FORMATS:
        raise ValidationError('Upload a PNG, JPG or WebP image.')
    if size[0] < AD_MIN_WIDTH:
        raise ValidationError(f'The image is too narrow ({size[0]} px). Minimum width {AD_MIN_WIDTH} px.')


class HealthPackage(models.Model):
    slug = models.SlugField(max_length=90, unique=True, blank=True, help_text='Used in the packages page link. Blank creates it from the English title.')
    title_en = models.CharField('title (English)', max_length=80)
    title_ar = models.CharField('title (Arabic)', max_length=80, blank=True, help_text='Required while the package is active.')
    subtitle_en = models.CharField('sub heading (English)', max_length=160, blank=True)
    subtitle_ar = models.CharField('sub heading (Arabic)', max_length=160, blank=True, help_text='Required while the package is active.')
    badge_en = models.CharField('label (English)', max_length=30, blank=True, help_text='Optional short label, e.g. "Most popular".')
    badge_ar = models.CharField('label (Arabic)', max_length=30, blank=True)
    actual_price = models.DecimalField('regular price (SAR)', max_digits=10, decimal_places=2, null=True, blank=True)
    offer_price = models.DecimalField('offer price (SAR)', max_digits=10, decimal_places=2, null=True, blank=True,
                                      help_text='Must be lower than the regular price.')
    offer_valid_from = models.DateField(null=True, blank=True, help_text='Blank: the offer has already started.')
    offer_valid_until = models.DateField(null=True, blank=True, help_text='Last day of the offer. Blank: no end date.')
    ad_image_en = models.ImageField('flyer image (English)', upload_to='packages/originals/', blank=True, validators=[validate_package_ad],
                                    help_text='Use a flyer image with readable text. PNG, JPG or WebP up to 2 MB, at least 800 px wide '
                                              '(1200 x 1600 recommended). Arabic falls back to English and the reverse.')
    ad_image_ar = models.ImageField('flyer image (Arabic)', upload_to='packages/originals/', blank=True, validators=[validate_package_ad])
    ad_image_alt_en = models.CharField('flyer alt text (English)', max_length=160, blank=True, help_text='Blank uses the package title.')
    ad_image_alt_ar = models.CharField('flyer alt text (Arabic)', max_length=160, blank=True)
    whatsapp_number = models.CharField('WhatsApp number', max_length=30, blank=True,
                                       help_text='Optional. Blank uses the Info strip WhatsApp number.')
    is_active = models.BooleanField(default=True, help_text='Untick to hide the package without deleting it.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.title_en

    def ad_stem(self, lang):
        return settings.MEDIA_ROOT / 'packages' / f'{self.slug}-{lang}'

    def ad_urls(self, lang):
        """URLs of the generated flyer (640 and 1200 px, webp and jpg), or None when that language has no flyer."""
        if not getattr(self, f'ad_image_{lang}') or not self.pk:
            return None
        base = f'{settings.MEDIA_URL}packages/{self.slug}-{lang}'
        return {'webp': f'{base}-640.webp', 'jpg': f'{base}-640.jpg',
                'webp_large': f'{base}-1200.webp', 'jpg_large': f'{base}-1200.jpg'}

    def clean(self):
        errors = {}
        if self.is_active:
            if not self.title_ar.strip():
                errors['title_ar'] = 'The Arabic title is required for an active package.'
            if not self.subtitle_ar.strip():
                errors['subtitle_ar'] = 'The Arabic sub heading is required for an active package.'
        for field in ('actual_price', 'offer_price'):
            value = getattr(self, field)
            if value is not None and value < 0:
                errors[field] = 'The price cannot be negative.'
        if self.offer_price is not None and 'offer_price' not in errors:
            if self.actual_price is None:
                errors['offer_price'] = 'Enter the regular price first: an offer needs one.'
            elif self.offer_price >= self.actual_price:
                errors['offer_price'] = 'The offer price must be lower than the regular price.'
        if self.offer_valid_from and self.offer_valid_until and self.offer_valid_until < self.offer_valid_from:
            errors['offer_valid_until'] = 'The end date cannot be before the start date.'
        if (self.whatsapp_number or '').strip():
            try:
                self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
            except ValidationError as e:
                errors['whatsapp_number'] = e.messages
        if errors:
            raise ValidationError(errors)

    def _unique_slug(self):
        base = slugify(self.title_en)[:80] or 'package'
        slug, n = base, 2
        while HealthPackage.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        old = HealthPackage.objects.filter(pk=self.pk).first() if self.pk else None
        super().save(*args, **kwargs)
        for lang in ('en', 'ar'):
            field = f'ad_image_{lang}'
            image = getattr(self, field)
            if old and old.ad_stem(lang) != self.ad_stem(lang):
                for w in AD_WIDTHS:
                    imaging.remove_variants(f'{old.ad_stem(lang)}-{w}', imaging.AD_FORMATS)
            if not image:
                for w in AD_WIDTHS:
                    imaging.remove_variants(f'{self.ad_stem(lang)}-{w}', imaging.AD_FORMATS)
                continue
            changed = old is None or getattr(old, field).name != image.name or old.ad_stem(lang) != self.ad_stem(lang)
            exists = all(imaging.variants_exist(f'{self.ad_stem(lang)}-{w}', imaging.AD_FORMATS) for w in AD_WIDTHS)
            if changed or not exists:
                imaging.make_ad_variants(image.path, self.ad_stem(lang), AD_WIDTHS)


@receiver(post_delete, sender=HealthPackage)
def _delete_package_files(sender, instance, **kwargs):
    for lang in ('en', 'ar'):
        for w in AD_WIDTHS:
            imaging.remove_variants(f'{instance.ad_stem(lang)}-{w}', imaging.AD_FORMATS)


class PackageTest(models.Model):
    package = models.ForeignKey(HealthPackage, on_delete=models.CASCADE, related_name='tests')
    name_en = models.CharField('test (English)', max_length=120)
    name_ar = models.CharField('test (Arabic)', max_length=120, blank=True, help_text='Blank shows the English name.')
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en


@receiver([post_save, post_delete], sender=InfoSlot)  # the default WhatsApp number
@receiver([post_save, post_delete], sender=HealthPackage)
@receiver([post_save, post_delete], sender=PackageTest)
def _clear_packages_cache(sender, **kwargs):
    cache.delete_many(PACKAGES_CACHE_KEYS)


# --- Google reviews ("What patients say"; replaces the testimonials section) ---
REVIEWS_CACHE_KEYS = [f'reviews_raw:{lang}' for lang in ('en', 'ar')]
REVIEW_TEXT_MAX = 800
GOOGLE_HOSTS = ('google.com', 'google.com.sa', 'g.page', 'goo.gl', 'maps.app.goo.gl', 'search.google.com')


def validate_google_url(value):
    from urllib.parse import urlsplit
    parts = urlsplit(value or '')
    host = (parts.hostname or '').lower()
    if parts.scheme != 'https' or not any(host == h or host.endswith('.' + h) for h in GOOGLE_HOSTS):
        raise ValidationError('Use an https link on a Google address (google.com, g.page, goo.gl, maps.app.goo.gl or search.google.com).')


def validate_review_text(text):
    if len(text) > REVIEW_TEXT_MAX:
        raise ValidationError(f'Keep the review under {REVIEW_TEXT_MAX} characters.')


def _riyadh_date():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=3))).date()   # Saudi Arabia has no daylight saving time


class GoogleReview(models.Model):
    """One review pasted from Google, shown as written."""
    author_name = models.CharField(max_length=80, help_text='The name as Google shows it.')
    rating = models.PositiveSmallIntegerField(choices=[(i, f'{i} star{"s" if i > 1 else ""}') for i in range(5, 0, -1)])
    review_date = models.DateField(help_text='The date of the review.')
    text = models.TextField(validators=[validate_review_text],
                            help_text='Paste the review exactly as it appears on Google. Do not change the wording, rating or date.')
    source_url = models.URLField('link to this review', max_length=500, blank=True, validators=[validate_google_url],
                                 help_text='Optional. Not shown on the website yet.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first; reviews with the same number show newest first.')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', '-review_date', '-id']

    def __str__(self):
        return f'{self.author_name} ({self.rating}/5)'

    def clean(self):
        errors = {}
        self.author_name = (self.author_name or '').strip()
        self.text = (self.text or '').strip()
        if not self.author_name:
            errors['author_name'] = 'Enter the name.'
        if not self.text:
            errors['text'] = 'Paste the review text.'
        if self.rating is not None and not 1 <= self.rating <= 5:
            errors['rating'] = 'The rating must be 1 to 5.'
        if self.review_date and self.review_date > _riyadh_date():
            errors['review_date'] = 'The date cannot be in the future.'
        if errors:
            raise ValidationError(errors)


class ReviewsSummary(models.Model):
    """The overall Google rating and the links (a single row)."""
    rating = models.DecimalField(max_digits=2, decimal_places=1, null=True, blank=True,
                                 validators=[MinValueValidator(0), MaxValueValidator(5)],
                                 help_text='The overall rating Google shows, e.g. 3.9.')
    review_count = models.PositiveIntegerField(null=True, blank=True,
                                               help_text='The total number of Google reviews, e.g. 1800 (shown as 1.8k).')
    google_reviews_url = models.URLField('"Read our Google reviews" link', max_length=500, blank=True, validators=[validate_google_url],
                                         help_text='Blank hides the button.')
    write_review_url = models.URLField('"Write a review" link', max_length=500, blank=True, validators=[validate_google_url],
                                       help_text='Optional. Blank hides the link.')
    updated_at = models.DateTimeField('last edited', auto_now=True)

    class Meta:
        verbose_name = 'reviews summary'
        verbose_name_plural = 'reviews summary'

    def __str__(self):
        return 'Reviews summary'

    @classmethod
    def get_solo(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        if (self.rating is None) != (self.review_count is None):
            missing = 'review_count' if self.review_count is None else 'rating'
            raise ValidationError({missing: 'Fill in both the rating and the review count, or leave both blank (the overall line is shown only when both are set).'})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


@receiver([post_save, post_delete], sender=GoogleReview)
@receiver([post_save, post_delete], sender=ReviewsSummary)
def _clear_reviews_cache(sender, **kwargs):
    cache.delete_many(REVIEWS_CACHE_KEYS)


# --- FAQ ("Before you visit.") ---
FAQ_CACHE_KEYS = [f'faq_raw:{lang}' for lang in ('en', 'ar')]
FAQ_QUESTION_MAX = 200
FAQ_ANSWER_MAX = 1200


def validate_faq_answer(text):
    if len(text) > FAQ_ANSWER_MAX:
        raise ValidationError(f'Keep the answer under {FAQ_ANSWER_MAX} characters.')


class FaqItem(models.Model):
    question_en = models.CharField('question (English)', max_length=FAQ_QUESTION_MAX)
    question_ar = models.CharField('question (Arabic)', max_length=FAQ_QUESTION_MAX, blank=True)
    answer_en = models.TextField('answer (English)', blank=True, validators=[validate_faq_answer],
                                 help_text='Plain text. Keep it short (20 to 80 words). Leave a blank line between paragraphs. State only facts that are on this website.')
    answer_ar = models.TextField('answer (Arabic)', blank=True, validators=[validate_faq_answer],
                                 help_text='Plain text. Leave a blank line between paragraphs.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True, help_text='Untick to hide the question. On the Arabic page, a question without Arabic text is hidden.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']
        verbose_name = 'FAQ item'

    def __str__(self):
        return self.question_en

    def clean(self):
        for name in ('question_en', 'question_ar', 'answer_en', 'answer_ar'):
            setattr(self, name, (getattr(self, name) or '').strip())
        errors = {}
        if not self.question_en:
            errors['question_en'] = 'Enter the question.'
        if self.is_active and not self.answer_en:
            errors['answer_en'] = 'Enter the answer before showing this question (or untick Is active).'
        if self.is_active and bool(self.question_ar) != bool(self.answer_ar):
            errors['answer_ar' if self.question_ar else 'question_ar'] = 'Fill in both the Arabic question and answer, or leave both blank.'
        if errors:
            raise ValidationError(errors)


@receiver([post_save, post_delete], sender=FaqItem)
def _clear_faq_cache(sender, **kwargs):
    cache.delete_many(FAQ_CACHE_KEYS)


# --- Contact section ("Get in touch" + "Find us") ---
CONTACT_CACHE_KEYS = [f'contact_raw:{lang}' for lang in ('en', 'ar')]


class ContactSettings(models.Model):
    """What the Info strip slots do not hold: the area, the address and the map links (a single row).
    Phone, WhatsApp, email and opening hours come from the Info strip slots (InfoSlot)."""
    area_en = models.CharField('area (English)', max_length=80, help_text='Neighbourhood and city for the heading, e.g. "Batha, Riyadh".')
    area_ar = models.CharField('area (Arabic)', max_length=80, help_text='e.g. البطحاء، الرياض')
    address_en = models.CharField('address (English)', max_length=300)
    address_ar = models.CharField('address (Arabic)', max_length=300)
    maps_url = models.URLField('Google Maps link', max_length=500, blank=True, validators=[validate_google_url],
                               help_text='Opened by the map card. Blank shows the card without a link.')
    directions_url = models.URLField('directions link', max_length=500, blank=True, validators=[validate_google_url],
                                     help_text='Optional. Blank builds one from the coordinates; with neither, the "Get directions" button is hidden.')
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    email_to = models.EmailField('email recipient', blank=True,
                                 help_text='Who "Continue by Email" writes to. Blank uses the Email slot of the Info strip.')
    chat_agent_enabled = models.BooleanField('show the Chat with agent button', default=False,
                                             help_text='Leave off until the chat service is ready.')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'contact settings'
        verbose_name_plural = 'contact settings'

    def __str__(self):
        return 'Contact settings'

    @classmethod
    def get_solo(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        errors = {}
        if (self.latitude is None) != (self.longitude is None):
            errors['longitude' if self.longitude is None else 'latitude'] = 'Fill in both the latitude and the longitude, or leave both blank.'
        elif self.latitude is not None:
            if not -90 <= self.latitude <= 90:
                errors['latitude'] = 'The latitude must be between -90 and 90.'
            if not -180 <= self.longitude <= 180:
                errors['longitude'] = 'The longitude must be between -180 and 180.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


@receiver([post_save, post_delete], sender=ContactSettings)
@receiver([post_save, post_delete], sender=InfoSlot)
@receiver([post_save, post_delete], sender=ServiceEnquiryItem)
def _clear_contact_cache(sender, **kwargs):
    cache.delete_many(CONTACT_CACHE_KEYS)

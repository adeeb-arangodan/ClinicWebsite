from types import SimpleNamespace

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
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
                                 help_text='Location only: an optional https:// maps link around the text.')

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
        if self.link_href and (self.key != self.LOCATION or not self.link_href.startswith('https://')):
            errors['link_href'] = 'Only the location slot can have a link, and it must start with https://'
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


class Department(models.Model):
    name_en = models.CharField('name (English)', max_length=80)
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True)
    slug = models.SlugField(unique=True, blank=True, help_text='Used by the filter chips. Filled in from the English name.')
    sort_order = models.PositiveIntegerField(default=0, help_text='Lower numbers show first.')
    is_active = models.BooleanField(default=True, help_text='Inactive departments get no filter chip; their doctors still show under "All".')

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name_en

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name_en)
        super().save(*args, **kwargs)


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
    """Singleton: texts and schedule-engine settings of the Our Doctors section."""
    eyebrow_en = models.CharField(max_length=60, blank=True, help_text='Blank uses "Our medical team".')
    eyebrow_ar = models.CharField(max_length=60, blank=True)
    heading_en = models.CharField(max_length=80, blank=True, help_text='Blank uses "Meet your doctors."')
    heading_ar = models.CharField(max_length=80, blank=True)
    subtitle_en = models.CharField(max_length=200, blank=True)
    subtitle_ar = models.CharField(max_length=200, blank=True)
    schedule_label_en = models.CharField(max_length=40, blank=True, help_text='Blank uses "Today\'s schedule".')
    schedule_label_ar = models.CharField(max_length=40, blank=True)
    disclaimer_en = models.CharField(max_length=200, blank=True)
    disclaimer_ar = models.CharField(max_length=200, blank=True)
    on_duty_label_en = models.CharField(max_length=40, blank=True)
    on_duty_label_ar = models.CharField(max_length=40, blank=True)
    enquire_label_en = models.CharField(max_length=60, blank=True)
    enquire_label_ar = models.CharField(max_length=60, blank=True)
    details_label_en = models.CharField(max_length=40, blank=True)
    details_label_ar = models.CharField(max_length=40, blank=True)
    schedule_rollover = models.TimeField(
        default=dtime(0, 0),
        help_text='The day changes at this time instead of midnight. Set 04:00 in Ramadan so an overnight shift '
                  '(10 PM-2 AM) still shows as today until 4 AM. Normally leave 00:00. Allowed: 00:00 to 06:00.')
    week_starts_on = models.SmallIntegerField(choices=WEEKDAY_CHOICES, default=5, help_text='First day of the week in schedule tables.')
    detail_pages_enabled = models.BooleanField(
        default=False, help_text='Tick only once doctor detail pages exist. Until then "More details" opens WhatsApp like "Enquire".')

    class Meta:
        verbose_name = 'doctors settings'
        verbose_name_plural = 'doctors settings'

    def __str__(self):
        return 'Doctors settings'

    @classmethod
    def get_solo(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def clean(self):
        if self.schedule_rollover and self.schedule_rollover > dtime(6, 0):
            raise ValidationError({'schedule_rollover': 'Choose a time between 00:00 and 06:00.'})

    def save(self, *args, **kwargs):
        self.pk = 1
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


@receiver(m2m_changed, sender=ScheduleOverride.doctors.through)
def _clear_doctors_cache_m2m(sender, **kwargs):
    cache.delete_many(DOCTORS_CACHE_KEYS)


INSURANCE_CACHE_KEYS = [f'insurance_section:{lang}' for lang in ('en', 'ar')]
LOGO_SIZE = 120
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
    if size[0] < LOGO_SIZE or size[1] < LOGO_SIZE:
        raise ValidationError(f'The logo is too small ({size[0]} x {size[1]}). Minimum {LOGO_SIZE} x {LOGO_SIZE}.')


class InsuranceProvider(models.Model):
    name_en = models.CharField('name (English)', max_length=80)
    name_ar = models.CharField('name (Arabic)', max_length=80, blank=True, help_text='Required while the provider is active.')
    logo = models.ImageField(upload_to='insurance/originals/', blank=True, validators=[validate_insurance_logo],
                             help_text='PNG, JPG or WebP up to 200 KB, at least 120 x 120 px, ideally square with a transparent '
                                       'background (240 x 240). Use only logos you are authorized to display.')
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
        return settings.MEDIA_ROOT / 'insurance' / f'{slugify(self.name_en) or "provider"}-{self.pk}-{LOGO_SIZE}'

    def logo_urls(self):
        """{webp, png, width, height} of the generated logo, or None without a logo."""
        if not self.logo or not self.pk:
            return None
        base = f'{settings.MEDIA_URL}insurance/{slugify(self.name_en) or "provider"}-{self.pk}-{LOGO_SIZE}'
        return {'webp': f'{base}.webp', 'png': f'{base}.png', 'width': LOGO_SIZE, 'height': LOGO_SIZE}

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
            imaging.make_logo_variants(self.logo.path, self._stem(), LOGO_SIZE)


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

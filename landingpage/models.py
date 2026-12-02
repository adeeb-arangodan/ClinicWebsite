from types import SimpleNamespace

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

import re

from . import imaging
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
    PACKAGES, HOURS, LOCATION, PHONE, EMAIL = 'packages', 'hours', 'location', 'phone', 'email'
    KEY_CHOICES = [(PACKAGES, 'Offer packages'), (HOURS, 'Opening hours'), (LOCATION, 'Location'),
                   (PHONE, 'Phone'), (EMAIL, 'Email')]
    NEEDS_VALUE = (HOURS, LOCATION, PHONE, EMAIL)

    key = models.CharField(max_length=20, unique=True, choices=KEY_CHOICES)
    is_enabled = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first.')
    value = models.CharField(
        max_length=300, blank=True,
        help_text='The text shown under the heading. Phone: type the numbers as normal text, '
                  'separated by " · " (links are made automatically). Email: the address.')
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
        if self.link_href and (self.key != self.LOCATION or not self.link_href.startswith('https://')):
            errors['link_href'] = 'Only the location slot can have a link, and it must start with https://'
        if errors:
            raise ValidationError(errors)


@receiver([post_save, post_delete], sender=InfoSlot)
def _clear_info_strip_cache(sender, **kwargs):
    cache.delete_many([f'info_strip:{lang}' for lang in ('en', 'ar')])


CONTACT_CACHE_KEY = 'clinic_contact'
SECTION_CACHE_KEYS = [f'service_section:{lang}' for lang in ('en', 'ar')]


class ClinicContact(models.Model):
    """Single row: the clinic's default WhatsApp number and the texts of the service-enquiry section."""
    whatsapp_number = models.CharField(
        max_length=15, blank=True,
        help_text='Default WhatsApp number with country code, e.g. +966 56 633 1262. '
                  'Used by every service that has no number of its own.')
    service_heading_en = models.CharField('heading (English)', max_length=100, blank=True)
    service_heading_ar = models.CharField('heading (Arabic)', max_length=100, blank=True)
    service_subtitle_en = models.CharField('subtitle (English)', max_length=200, blank=True)
    service_subtitle_ar = models.CharField('subtitle (Arabic)', max_length=200, blank=True)
    service_badge_en = models.CharField('badge (English)', max_length=40, blank=True)
    service_badge_ar = models.CharField('badge (Arabic)', max_length=40, blank=True)

    class Meta:
        verbose_name = 'clinic contact'
        verbose_name_plural = 'clinic contact'

    def __str__(self):
        return 'Clinic contact'

    @classmethod
    def get_solo(cls):
        contact = cache.get(CONTACT_CACHE_KEY)
        if contact is None:
            contact, _ = cls.objects.get_or_create(pk=1)
            cache.set(CONTACT_CACHE_KEY, contact, 3600)
        return contact

    def clean(self):
        try:
            self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        except ValidationError as e:
            raise ValidationError({'whatsapp_number': e.messages})

    def save(self, *args, **kwargs):
        self.pk = 1
        self.whatsapp_number = normalize_whatsapp(self.whatsapp_number)
        super().save(*args, **kwargs)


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
        help_text="Leave blank to use the clinic's default WhatsApp number. Include the country code.")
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


@receiver([post_save, post_delete], sender=ClinicContact)
@receiver([post_save, post_delete], sender=ServiceEnquiryItem)
def _clear_service_section_cache(sender, **kwargs):
    cache.delete_many(SECTION_CACHE_KEYS + [CONTACT_CACHE_KEY])

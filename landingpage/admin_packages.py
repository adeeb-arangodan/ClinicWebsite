"""Django admin for the Health Checkup Packages section (imported by admin.py)."""
from django.contrib import admin, messages
from django.utils.html import format_html

from .models import HealthPackage, PackageTest
from .packages import riyadh_today


class PackageTestInline(admin.TabularInline):
    model = PackageTest
    extra = 3
    fields = ('name_en', 'name_ar', 'sort_order')


@admin.register(HealthPackage)
class HealthPackageAdmin(admin.ModelAdmin):
    list_display = ('title_en', 'title_ar', 'actual_price', 'offer_price', 'offer_status', 'is_active', 'sort_order')
    list_display_links = ('title_en',)
    list_editable = ('is_active', 'sort_order')
    search_fields = ('title_en', 'title_ar')
    ordering = ('sort_order', 'id')
    inlines = [PackageTestInline]
    readonly_fields = ('ad_preview_en', 'ad_preview_ar', 'created_at', 'updated_at')
    prepopulated_fields = {}
    fieldsets = (
        ('Title', {'fields': (('title_en', 'title_ar'), ('subtitle_en', 'subtitle_ar'), ('badge_en', 'badge_ar'), 'slug')}),
        ('Prices', {'fields': (('actual_price', 'offer_price'), ('offer_valid_from', 'offer_valid_until'))}),
        ('Flyer image', {'fields': (('ad_image_en', 'ad_image_ar'), ('ad_preview_en', 'ad_preview_ar'),
                                    ('ad_image_alt_en', 'ad_image_alt_ar'))}),
        ('Enquiry', {'fields': ('whatsapp_number',)}),
        ('Display', {'fields': ('is_active', 'sort_order')}),
        ('History', {'fields': (('created_at', 'updated_at'),), 'classes': ('collapse',)}),
    )

    @admin.display(description='Offer')
    def offer_status(self, obj):
        if obj.offer_price is None:
            return '-'
        today = riyadh_today()
        if obj.offer_valid_from and today < obj.offer_valid_from:
            return 'Scheduled'
        if obj.offer_valid_until and today > obj.offer_valid_until:
            return 'Expired'
        return 'Active'

    def _preview(self, obj, lang):
        urls = obj.ad_urls(lang)
        if not urls:
            return 'No image.'
        return format_html('<img src="{}" width="120" style="border-radius:8px" alt="">', urls['jpg'])

    @admin.display(description='Preview (English)')
    def ad_preview_en(self, obj):
        return self._preview(obj, 'en')

    @admin.display(description='Preview (Arabic)')
    def ad_preview_ar(self, obj):
        return self._preview(obj, 'ar')

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        package = form.instance
        if package.is_active and not package.tests.exists():
            messages.warning(request, f'"{package}" is active but has no tests listed.')

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

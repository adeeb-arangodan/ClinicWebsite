"""Django admin for the Insurance Information section (imported by admin.py)."""
from django.contrib import admin, messages
from django.utils.html import format_html

from .models import InsuranceProvider, InsuranceSettings

MANY_PROVIDERS = 24


def _warn_if_many(request):
    active = InsuranceProvider.objects.filter(is_active=True).count()
    if active > MANY_PROVIDERS:
        messages.warning(request, f'{active} insurance providers are active. More than {MANY_PROVIDERS} makes the moving '
                                  'strip long and the page heavier; consider hiding some.')


@admin.register(InsuranceProvider)
class InsuranceProviderAdmin(admin.ModelAdmin):
    list_display = ('thumbnail', 'name_en', 'name_ar', 'is_active', 'sort_order')
    list_display_links = ('thumbnail', 'name_en')
    list_editable = ('is_active', 'sort_order')
    search_fields = ('name_en', 'name_ar')
    ordering = ('sort_order', 'id')
    readonly_fields = ('logo_preview', 'created_at', 'updated_at')
    fieldsets = (
        ('Name', {'fields': (('name_en', 'name_ar'),)}),
        ('Logo', {'fields': ('logo', 'logo_preview', ('logo_alt_en', 'logo_alt_ar'))}),
        ('Display', {'fields': ('is_active', 'sort_order')}),
        ('History', {'fields': (('created_at', 'updated_at'),), 'classes': ('collapse',)}),
    )

    @admin.display(description='Logo')
    def thumbnail(self, obj):
        urls = obj.logo_urls()
        if not urls:
            return '-'
        return format_html('<img src="{}" width="40" height="40" style="object-fit:contain" alt="">', urls['png'])

    @admin.display(description='Preview')
    def logo_preview(self, obj):
        urls = obj.logo_urls()
        if not urls:
            return 'No logo: the card shows a shield icon.'
        return format_html('<img src="{}" width="120" height="120" style="object-fit:contain;background:#e3f6f0;border-radius:50%" alt="">', urls['png'])

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _warn_if_many(request)

    def changelist_view(self, request, extra_context=None):
        _warn_if_many(request)
        return super().changelist_view(request, extra_context)


@admin.register(InsuranceSettings)
class InsuranceSettingsAdmin(admin.ModelAdmin):
    fields = ('whatsapp', 'phone')

    def has_add_permission(self, request):
        return not InsuranceSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

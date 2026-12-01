from django.contrib import admin
from django.utils.html import format_html

from .models import InfoSlot, PageSeo, Slide


@admin.register(PageSeo)
class PageSeoAdmin(admin.ModelAdmin):
    list_display = ('key', 'path', 'title', 'is_published')

    def has_delete_permission(self, request, obj=None):
        return not (obj and obj.key == 'home')


@admin.register(Slide)
class SlideAdmin(admin.ModelAdmin):
    list_display = ('thumbnail', 'slug', 'page', 'order', 'is_active')
    list_display_links = ('thumbnail', 'slug')
    list_editable = ('order', 'is_active')
    list_filter = ('page', 'is_active')
    ordering = ('page', 'order')

    @admin.display(description='Preview')
    def thumbnail(self, obj):
        return format_html('<img src="{}" alt="" style="height:40px">', obj.desktop.jpg)


@admin.register(InfoSlot)
class InfoSlotAdmin(admin.ModelAdmin):
    list_display = ('key', 'value', 'order', 'is_enabled')
    list_editable = ('order', 'is_enabled')
    ordering = ('order',)

    def get_readonly_fields(self, request, obj=None):
        return ('key',) if obj else ()

    def has_add_permission(self, request):
        # Slot types are fixed in code: one row per key, no new types.
        return InfoSlot.objects.count() < len(InfoSlot.KEY_CHOICES)

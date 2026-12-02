from django.contrib import admin, messages
from django.utils.html import format_html

from .models import ClinicContact, InfoSlot, PageSeo, ServiceEnquiryItem, Slide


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


@admin.register(ServiceEnquiryItem)
class ServiceEnquiryItemAdmin(admin.ModelAdmin):
    MAX_ACTIVE = 12

    list_display = ('name_en', 'name_ar', 'number_used', 'is_active', 'sort_order', 'updated_at')
    list_editable = ('is_active', 'sort_order')
    list_filter = ('is_active',)
    search_fields = ('name_en', 'name_ar')
    fields = (('name_en', 'name_ar'), 'whatsapp_number', ('message_en', 'message_ar'), ('sort_order', 'is_active'))

    @admin.display(description='WhatsApp number used')
    def number_used(self, obj):
        if obj.whatsapp_number:
            return obj.whatsapp_number
        default = ClinicContact.get_solo().whatsapp_number
        if default:
            return format_html('<span style="color:#6c757d">Uses default ({})</span>', default)
        return format_html('<span style="color:#b00020">No number - hidden on site</span>')

    def _warn_if_many(self, request):
        active = ServiceEnquiryItem.objects.filter(is_active=True).count()
        if active > self.MAX_ACTIVE:
            self.message_user(request, f'{active} services are active. More than {self.MAX_ACTIVE} makes the '
                                       'section long; consider hiding some.', messages.WARNING)

    def changelist_view(self, request, extra_context=None):
        if request.method == 'GET':
            self._warn_if_many(request)
        return super().changelist_view(request, extra_context)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._warn_if_many(request)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)  # deactivate instead of deleting
        return actions

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(ClinicContact)
class ClinicContactAdmin(admin.ModelAdmin):
    fieldsets = (
        (None, {'fields': ('whatsapp_number',)}),
        ('Service enquiry section', {'fields': (('service_heading_en', 'service_heading_ar'),
                                                ('service_subtitle_en', 'service_subtitle_ar'),
                                                ('service_badge_en', 'service_badge_ar')),
                                     'description': 'Leave a text blank to use the built-in wording.'}),
    )

    def has_add_permission(self, request):
        return not ClinicContact.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

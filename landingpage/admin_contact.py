from django.contrib import admin

from .models import ContactSettings


@admin.register(ContactSettings)
class ContactSettingsAdmin(admin.ModelAdmin):
    readonly_fields = ('heading_preview',)
    fieldsets = (
        ('Address', {'fields': (('area_en', 'area_ar'), ('address_en', 'address_ar'), 'heading_preview'),
                     'description': 'Phone, WhatsApp, email and opening hours are edited under <strong>Info strip</strong> (one place for each), '
                                    'and they also show here in the Contact section.'}),
        ('Map links', {'fields': ('maps_url', 'directions_url', ('latitude', 'longitude'))}),
        ('Email', {'fields': ('email_to',)}),
        ('Floating buttons', {'fields': ('chat_agent_enabled',),
                              'description': 'The Call and WhatsApp buttons use the numbers in the Info strip.'}),
    )

    @admin.display(description='Heading preview')
    def heading_preview(self, obj):
        from .views import UI
        if not obj.area_en and not obj.area_ar:
            return '-'
        return f"{UI['en']['ct_find_heading'].format(area=obj.area_en)}   |   {UI['ar']['ct_find_heading'].format(area=obj.area_ar)}"

    def has_add_permission(self, request):
        return not ContactSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

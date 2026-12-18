from django.contrib import admin
from django.db.models import Count
from django.utils.html import format_html

from .models import ClinicPhoto, ClinicPhotoTag


@admin.register(ClinicPhotoTag)
class ClinicPhotoTagAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_ar', 'photo_count', 'sort_order', 'is_active')
    list_editable = ('sort_order', 'is_active')
    prepopulated_fields = {'slug': ('name_en',)}
    search_fields = ('name_en', 'name_ar')

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_photos=Count('photos'))

    @admin.display(description='photos', ordering='_photos')
    def photo_count(self, obj):
        return obj._photos

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser   # a tag used by photos cannot be deleted anyway (PROTECT)


@admin.register(ClinicPhoto)
class ClinicPhotoAdmin(admin.ModelAdmin):
    list_display = ('thumbnail', 'tag', 'alt_en', 'featured', 'is_active', 'sort_order')
    list_display_links = ('thumbnail', 'alt_en')
    list_editable = ('featured', 'is_active', 'sort_order')
    list_filter = ('tag', 'is_active', 'featured')
    search_fields = ('alt_en', 'alt_ar', 'title_en', 'title_ar')
    readonly_fields = ('image_preview',)
    fieldsets = (
        ('Photo', {'fields': ('image', 'image_preview', 'tag')}),
        ('Texts', {'fields': (('alt_en', 'alt_ar'), ('title_en', 'title_ar'))}),
        ('Visibility', {'fields': ('featured', 'is_active', 'sort_order')}),
    )

    @admin.display(description='photo')
    def thumbnail(self, obj):
        urls = obj.image_urls()
        return format_html('<img src="{}" alt="" style="height:44px;border-radius:6px">', urls['jpg_small']) if urls else '-'

    @admin.display(description='preview')
    def image_preview(self, obj):
        urls = obj.image_urls() if obj.pk else None
        if not urls:
            return 'Save the photo to see a preview.'
        return format_html('<img src="{}" width="320" style="border-radius:10px" alt="">', urls['jpg_small'])

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

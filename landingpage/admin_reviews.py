from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .models import GoogleReview, ReviewsSummary

STALE_DAYS = 90


@admin.register(GoogleReview)
class GoogleReviewAdmin(admin.ModelAdmin):
    list_display = ('stars', 'author_name', 'review_date', 'excerpt', 'is_active', 'sort_order')
    list_display_links = ('stars', 'author_name')
    list_editable = ('is_active', 'sort_order')
    list_filter = ('rating', 'is_active')
    search_fields = ('author_name', 'text')
    date_hierarchy = 'review_date'
    fieldsets = (
        ('Review', {'fields': ('author_name', 'rating', 'review_date', 'text')}),
        ('Visibility', {'fields': ('is_active', 'sort_order', 'source_url')}),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == 'text':
            field.widget.attrs['rows'] = 6
        return field

    @admin.display(description='stars', ordering='rating')
    def stars(self, obj):
        return '★' * obj.rating + '☆' * (5 - obj.rating)

    @admin.display(description='review')
    def excerpt(self, obj):
        return obj.text if len(obj.text) <= 60 else obj.text[:57] + '...'

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(ReviewsSummary)
class ReviewsSummaryAdmin(admin.ModelAdmin):
    readonly_fields = ('example', 'updated_at')
    fieldsets = (
        ('Overall rating', {'fields': ('rating', 'review_count', 'example'),
                            'description': 'Copy these two numbers from Google exactly as shown there. They are not updated automatically.'}),
        ('Links', {'fields': ('google_reviews_url', 'write_review_url')}),
        (None, {'fields': ('updated_at',)}),
    )

    @admin.display(description='Shown as')
    def example(self, obj):
        from .reviews import format_count, format_rating
        if obj.rating is None or obj.review_count is None:
            return 'Not shown (fill in both the rating and the count).'
        return format_html('{} out of 5 &middot; {} Google reviews', format_rating(obj.rating, 'en'), format_count(obj.review_count, 'en'))

    def _warn_if_stale(self, request):
        s = ReviewsSummary.objects.filter(pk=1).first()
        if s and s.rating is not None and s.updated_at < timezone.now() - timedelta(days=STALE_DAYS):
            messages.warning(request, f'The overall rating was last edited more than {STALE_DAYS} days ago. Check it against Google.')

    def changelist_view(self, request, extra_context=None):
        self._warn_if_stale(request)
        return super().changelist_view(request, extra_context)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        self._warn_if_stale(request)
        return super().change_view(request, object_id, form_url, extra_context)

    def has_add_permission(self, request):
        return not ReviewsSummary.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

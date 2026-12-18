from django.contrib import admin

from .models import FaqItem


class HasArabicFilter(admin.SimpleListFilter):
    title = 'Arabic version'
    parameter_name = 'has_arabic'

    def lookups(self, request, model_admin):
        return (('yes', 'Has Arabic'), ('no', 'No Arabic'))

    def queryset(self, request, queryset):
        from django.db.models import Q
        both = Q(question_ar__gt='') & Q(answer_ar__gt='')
        if self.value() == 'yes':
            return queryset.filter(both)
        if self.value() == 'no':
            return queryset.exclude(both)
        return queryset


@admin.register(FaqItem)
class FaqItemAdmin(admin.ModelAdmin):
    list_display = ('question_en', 'has_arabic', 'has_answer', 'is_active', 'sort_order')
    list_editable = ('is_active', 'sort_order')
    list_filter = ('is_active', HasArabicFilter)
    search_fields = ('question_en', 'question_ar', 'answer_en', 'answer_ar')
    fieldsets = (
        ('English', {'fields': ('question_en', 'answer_en')}),
        ('Arabic', {'fields': ('question_ar', 'answer_ar'),
                    'description': 'Fill in both, or leave both blank. A question without Arabic text is hidden on the Arabic page.'}),
        ('Visibility', {'fields': ('is_active', 'sort_order'),
                        'description': 'Keep the facts here (walk-in policy, insurers, turnaround times) in step with the rest of the site and the clinic\'s real practice.'}),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ('answer_en', 'answer_ar'):
            field.widget.attrs['rows'] = 6
        return field

    @admin.display(boolean=True, description='Arabic')
    def has_arabic(self, obj):
        return bool(obj.question_ar and obj.answer_ar)

    @admin.display(boolean=True, description='Answer')
    def has_answer(self, obj):
        return bool(obj.answer_en)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

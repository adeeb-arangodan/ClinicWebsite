"""Django admin for the Our Doctors section (imported by admin.py)."""
from datetime import datetime, time, timezone

from django import forms
from django.contrib import admin, messages
from django.contrib.admin import SimpleListFilter
from django.db import transaction
from django.forms import BaseInlineFormSet
from django.template.response import TemplateResponse
from django.utils.html import format_html

from . import schedule
from .models import (WEEKDAY_CHOICES, Department, Doctor, DoctorScheduleSlot, DoctorsSettings, ScheduleOverride,
                     ScheduleOverrideSlot, SchedulePeriod, check_slot_rows)


class SlotFormSetBase(BaseInlineFormSet):
    """Checks all the rows of one schedule together: overlaps (also across midnight), max 3 per day, off vs working."""

    def row_groups(self):
        groups = {}
        for form in self.forms:
            cd = getattr(form, 'cleaned_data', None)
            if not cd or cd.get('DELETE'):
                continue
            groups.setdefault(self.group_key(cd), []).append(self.row(cd))
        return groups.values()

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        for rows in self.row_groups():
            check_slot_rows(rows)


class DoctorSlotFormSet(SlotFormSetBase):
    def group_key(self, cd):
        return cd.get('period')

    def row(self, cd):
        return (cd.get('weekday'), cd.get('slot_type') == DoctorScheduleSlot.OFF, cd.get('start_time'), cd.get('end_time'))


class OverrideSlotFormSet(SlotFormSetBase):
    def group_key(self, cd):
        return 0

    def row(self, cd):
        return (0, False, cd.get('start_time'), cd.get('end_time'))


class DoctorScheduleSlotInline(admin.TabularInline):
    model = DoctorScheduleSlot
    formset = DoctorSlotFormSet
    extra = 1
    fields = ('period', 'weekday', 'slot_type', 'start_time', 'end_time', 'note_en', 'note_ar', 'sort_order')
    ordering = ('period', 'weekday', 'sort_order', 'start_time')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_ar', 'icon', 'accent', 'show_in_services', 'has_details', 'is_active', 'sort_order')
    list_editable = ('show_in_services', 'is_active', 'sort_order')
    prepopulated_fields = {'slug': ('name_en',)}
    search_fields = ('name_en', 'name_ar')
    readonly_fields = ('image_preview',)
    fieldsets = (
        ('Names', {'fields': (('name_en', 'name_ar'), 'slug')}),
        ('Card on the home page', {
            'description': 'The department name and the main description are what the card shows.',
            'fields': ('main_description_en', 'main_description_ar')}),
        ('Look', {'fields': (('icon', 'accent'),)}),
        ('Contact', {'fields': ('whatsapp_number',)}),
        ('Department page (coming later)', {
            'description': 'Stored for the department page we will build later. None of this is shown on the website yet.',
            'fields': ('sub_description_en', 'sub_description_ar', 'image', 'image_preview', ('image_alt_en', 'image_alt_ar'))}),
        ('Visibility', {'fields': ('show_in_services', 'is_active', 'sort_order')}),
    )

    @admin.display(description='details', boolean=True)
    def has_details(self, obj):
        return bool(obj.sub_description_en or obj.sub_description_ar)

    @admin.display(description='current image')
    def image_preview(self, obj):
        urls = obj.image_urls() if obj and obj.pk else None
        if not urls:
            return '-'
        return format_html('<img src="{}" width="240" style="border-radius:8px" alt="">', urls['jpg_small'])

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ('sub_description_en', 'sub_description_ar'):
            field.widget.attrs.update(rows=12, style='width:90%')
        return field

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(SchedulePeriod)
class SchedulePeriodAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'name_ar', 'date_from', 'date_to', 'is_active')
    list_editable = ('is_active',)


class CopyPeriodForm(forms.Form):
    period = forms.ModelChoiceField(SchedulePeriod.objects.all(), label='Copy the regular schedule into this period')


class CopyDayForm(forms.Form):
    period = forms.ModelChoiceField(SchedulePeriod.objects.all(), required=False, empty_label='Regular schedule',
                                    label='Schedule')
    source_day = forms.TypedChoiceField(choices=WEEKDAY_CHOICES, coerce=int, label='Copy the hours of')
    target_days = forms.TypedMultipleChoiceField(choices=WEEKDAY_CHOICES, coerce=int, label='to these days',
                                                 widget=forms.CheckboxSelectMultiple)


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ('thumbnail', 'name_en', 'name_ar', 'department', 'is_published', 'sort_order')
    list_display_links = ('thumbnail', 'name_en')
    list_editable = ('is_published', 'sort_order')
    list_filter = ('department', 'is_published')
    search_fields = ('name_en', 'name_ar', 'slug')
    prepopulated_fields = {'slug': ('name_en',)}
    inlines = [DoctorScheduleSlotInline]
    actions = ['copy_regular_to_period', 'copy_day_to_days']
    fieldsets = (
        (None, {'fields': (('name_en', 'name_ar'), 'slug', 'department', ('qualification_en', 'qualification_ar'),
                           ('is_published', 'sort_order'))}),
        ('Card', {'fields': ('photo', ('photo_alt_en', 'photo_alt_ar'), ('display_note_en', 'display_note_ar'),
                             'whatsapp_number')}),
        ('Detail page (later)', {'classes': ('collapse',), 'fields': (
            ('speciality_en', 'speciality_ar'), ('bio_en', 'bio_ar'), 'years_of_experience', 'languages_spoken',
            'registration_number', ('meta_title_en', 'meta_title_ar'), ('meta_description_en', 'meta_description_ar'))}),
    )

    @admin.display(description='Photo')
    def thumbnail(self, obj):
        urls = obj.photo_urls()
        return format_html('<img src="{}" alt="" style="height:40px">', urls[480].jpg) if urls else '-'

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)  # unpublish instead of deleting
        return actions

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def _confirm(self, request, queryset, form_class, action, title):
        """Show the options page; returns the validated form once the user confirms, else a response."""
        if 'apply' in request.POST:
            form = form_class(request.POST)
            if form.is_valid():
                return form
        else:
            form = form_class()
        context = {**self.admin_site.each_context(request), 'title': title, 'form': form, 'queryset': queryset,
                   'action': action, 'opts': self.model._meta}
        return TemplateResponse(request, 'admin/landingpage/copy_schedule.html', context)

    @admin.action(description='Copy the regular schedule into a seasonal period')
    def copy_regular_to_period(self, request, queryset):
        result = self._confirm(request, queryset, CopyPeriodForm, 'copy_regular_to_period', 'Copy regular schedule into a period')
        if not isinstance(result, forms.Form):
            return result
        period = result.cleaned_data['period']
        for doctor in queryset:
            if doctor.slots.filter(period=period).exists():
                self.message_user(request, f'{doctor} already has slots in "{period.name_en}"; skipped.', messages.WARNING)
                continue
            copies = [DoctorScheduleSlot(doctor=doctor, period=period, weekday=s.weekday, slot_type=s.slot_type,
                                         start_time=s.start_time, end_time=s.end_time, note_en=s.note_en,
                                         note_ar=s.note_ar, sort_order=s.sort_order)
                      for s in doctor.slots.filter(period__isnull=True)]
            DoctorScheduleSlot.objects.bulk_create(copies)
            self.message_user(request, f'Copied {len(copies)} slots for {doctor}.')

    @admin.action(description="Copy one day's hours to other days")
    def copy_day_to_days(self, request, queryset):
        result = self._confirm(request, queryset, CopyDayForm, 'copy_day_to_days', "Copy one day's hours to other days")
        if not isinstance(result, forms.Form):
            return result
        data = result.cleaned_data
        for doctor in queryset:
            own = doctor.slots.filter(period=data['period'])
            source = list(own.filter(weekday=data['source_day']))
            if not source:
                self.message_user(request, f'{doctor} has no slots on that day; skipped.', messages.WARNING)
                continue
            targets = [d for d in data['target_days'] if d != data['source_day']]
            rows = [(s.weekday, s.slot_type == DoctorScheduleSlot.OFF, s.start_time, s.end_time)
                    for s in own.exclude(weekday__in=targets)]
            rows += [(day, s.slot_type == DoctorScheduleSlot.OFF, s.start_time, s.end_time)
                     for day in targets for s in source]
            errors = schedule.validate_slots(rows)
            if errors:
                self.message_user(request, f'{doctor}: not copied. ' + ' '.join(errors), messages.ERROR)
                continue
            with transaction.atomic():
                own.filter(weekday__in=targets).delete()
                DoctorScheduleSlot.objects.bulk_create([
                    DoctorScheduleSlot(doctor=doctor, period=data['period'], weekday=day, slot_type=s.slot_type,
                                       start_time=s.start_time, end_time=s.end_time, note_en=s.note_en,
                                       note_ar=s.note_ar, sort_order=s.sort_order)
                    for day in targets for s in source])
            self.message_user(request, f'Copied the hours for {doctor}.')


class WhenFilter(SimpleListFilter):
    title = 'when'
    parameter_name = 'when'

    def lookups(self, request, model_admin):
        return [('upcoming', 'Upcoming'), ('expired', 'Expired'), ('all', 'All')]

    def value(self):
        return super().value() or 'upcoming'

    def choices(self, changelist):
        for lookup, title in self.lookup_choices:
            yield {'selected': self.value() == lookup, 'query_string': changelist.get_query_string({self.parameter_name: lookup}),
                   'display': title}

    def queryset(self, request, queryset):
        today = schedule.schedule_date(datetime.now(timezone.utc), time(0, 0))
        if self.value() == 'upcoming':
            return queryset.filter(date_to__gte=today)
        if self.value() == 'expired':
            return queryset.filter(date_to__lt=today)
        return queryset


class ScheduleOverrideForm(forms.ModelForm):
    class Meta:
        model = ScheduleOverride
        fields = '__all__'

    def clean(self):
        data = super().clean()
        if not data.get('applies_to_all_doctors') and not data.get('doctors'):
            raise forms.ValidationError('Pick at least one doctor, or tick "applies to all doctors".')
        return data


class ScheduleOverrideSlotInline(admin.TabularInline):
    model = ScheduleOverrideSlot
    formset = OverrideSlotFormSet
    extra = 1
    fields = ('start_time', 'end_time', 'sort_order')


@admin.register(ScheduleOverride)
class ScheduleOverrideAdmin(admin.ModelAdmin):
    LONG_DAYS = 60

    form = ScheduleOverrideForm
    list_display = ('dates', 'scope', 'mode', 'note_en', 'is_active')
    list_filter = (WhenFilter, 'mode', 'is_active')
    filter_horizontal = ('doctors',)
    inlines = [ScheduleOverrideSlotInline]
    fields = (('date_from', 'date_to'), 'applies_to_all_doctors', 'doctors', 'mode', ('note_en', 'note_ar'), 'is_active')

    @admin.display(description='Dates')
    def dates(self, obj):
        return str(obj.date_from) if obj.date_from == obj.date_to else f'{obj.date_from} to {obj.date_to}'

    @admin.display(description='Applies to')
    def scope(self, obj):
        if obj.applies_to_all_doctors:
            return 'All doctors'
        return ', '.join(d.name_en for d in obj.doctors.all())

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('doctors')

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        obj = form.instance
        if (obj.date_to - obj.date_from).days > self.LONG_DAYS:
            self.message_user(request, f'This override spans more than {self.LONG_DAYS} days.', messages.WARNING)
        clashes = ScheduleOverride.objects.filter(is_active=True, date_from__lte=obj.date_to, date_to__gte=obj.date_from).exclude(pk=obj.pk)
        mine = {d.pk for d in obj.doctors.all()}
        for other in clashes.prefetch_related('doctors'):
            if obj.applies_to_all_doctors or other.applies_to_all_doctors or mine & {d.pk for d in other.doctors.all()}:
                self.message_user(request, f'Overlaps another override on the same dates: {other}. '
                                           'The most recently saved one wins.', messages.WARNING)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(DoctorsSettings)
class DoctorsSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not DoctorsSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Create the "Clinic editors" staff group (idempotent).'

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name='Clinic editors')
        codenames = [f'{p}_serviceenquiryitem' for p in ('add', 'change', 'view')]
        codenames += ['change_cliniccontact', 'view_cliniccontact']
        group.permissions.set(Permission.objects.filter(content_type__app_label='landingpage', codename__in=codenames))
        self.stdout.write(f'Group "{group.name}" has {group.permissions.count()} permissions.')

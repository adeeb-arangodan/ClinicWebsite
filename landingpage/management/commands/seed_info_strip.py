from django.core.management.base import BaseCommand

from landingpage.models import InfoSlot

SLOTS = [
    {'key': InfoSlot.PACKAGES},
    {'key': InfoSlot.HOURS, 'value': '6 AM - 11 PM, every day',
     'value_ar': 'من 6 صباحًا إلى 11 مساءً، يوميًا'},
    {'key': InfoSlot.LOCATION, 'value': 'TODO: correct location (spec question 2)'},
    {'key': InfoSlot.PHONE, 'value': '+966 56 633 1262'},
    {'key': InfoSlot.WHATSAPP, 'value': '+966 56 633 1262'},
    {'key': InfoSlot.EMAIL, 'value': 'info@example.com'},
]


class Command(BaseCommand):
    help = 'Create the info strip slots with draft values (skips slots that already exist).'

    def handle(self, *args, **options):
        for order, data in enumerate(SLOTS, start=1):
            _, created = InfoSlot.objects.get_or_create(
                key=data['key'], defaults={**data, 'order': order})
            self.stdout.write(f"{'added' if created else 'skip'} {data['key']}")

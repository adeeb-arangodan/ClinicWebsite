from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Write all site content (doctors, schedules, info strip, departments, FAQ, contact...) to a JSON file. Admin users are not included.'

    def add_arguments(self, parser):
        parser.add_argument('path', nargs='?', default='deploy/landingpage_data.json')

    def handle(self, *args, **opts):
        call_command('dumpdata', 'landingpage', indent=2, output=opts['path'])
        self.stdout.write(self.style.SUCCESS(f"Content written to {opts['path']}. Copy the media/ folder as well (photos)."))

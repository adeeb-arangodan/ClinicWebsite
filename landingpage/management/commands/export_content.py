import shutil
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

SEED_DIR = Path(__file__).resolve().parents[2] / 'seed'


class Command(BaseCommand):
    help = ('Write all site content (doctors, schedules, info strip, departments, FAQ, contact...) to a JSON file. '
            'Admin users are not included. With --seed it refreshes the content that migration 0030 loads into new databases.')

    def add_arguments(self, parser):
        parser.add_argument('path', nargs='?', default='deploy/landingpage_data.json')
        parser.add_argument('--seed', action='store_true',
                            help='Write landingpage/seed/landingpage_data.json and copy media/ to landingpage/seed/files/ '
                                 '(commit both: a new server then gets this content from "migrate").')

    def handle(self, *args, **opts):
        if not opts['seed']:
            call_command('dumpdata', 'landingpage', indent=2, output=opts['path'])
            self.stdout.write(self.style.SUCCESS(f"Content written to {opts['path']}. Copy the media/ folder as well (photos)."))
            return
        SEED_DIR.mkdir(exist_ok=True)
        call_command('dumpdata', 'landingpage', indent=1, output=str(SEED_DIR / 'landingpage_data.json'))
        files = SEED_DIR / 'files'
        shutil.rmtree(files, ignore_errors=True)
        shutil.copytree(settings.MEDIA_ROOT, files)
        self.stdout.write(self.style.SUCCESS(f'Seed content refreshed in {SEED_DIR}. Commit landingpage/seed/.'))

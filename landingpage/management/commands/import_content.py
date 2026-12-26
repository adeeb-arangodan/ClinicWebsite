from django.apps import apps
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError


class Command(BaseCommand):
    help = ('Replace the site content of this database with a file written by export_content. Run migrate first. '
            'The starter rows created by the migrations are removed first (they would clash with the exported rows). '
            'Admin users are not touched.')

    def add_arguments(self, parser):
        parser.add_argument('path', nargs='?', default='deploy/landingpage_data.json')
        parser.add_argument('--yes', action='store_true', help='Do not ask for confirmation.')

    def handle(self, *args, **opts):
        if not opts['yes'] and input('This replaces all landingpage content in this database. Type "yes" to continue: ') != 'yes':
            raise CommandError('Cancelled.')
        with transaction.atomic():
            pending = list(apps.get_app_config('landingpage').get_models())
            while pending:                      # tables that others protect are deleted after the tables that point to them
                still = []
                for model in pending:
                    try:
                        with transaction.atomic():
                            model._default_manager.all().delete()
                    except ProtectedError:
                        still.append(model)
                if len(still) == len(pending):
                    raise CommandError('Could not clear: ' + ', '.join(m.__name__ for m in still))
                pending = still
            call_command('loaddata', opts['path'], verbosity=0)
        self.stdout.write(self.style.SUCCESS('Content imported. Copy the media/ folder as well (photos).'))

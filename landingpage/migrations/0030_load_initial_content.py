"""Load the clinic content (landingpage/seed/) into a brand new database.

The content is whatever the admin held when `py manage.py export_content --seed` was last run: doctors, schedules,
info strip, departments, packages, insurance providers, FAQ, contact details... with their photos.

It only runs on a fresh database (still only the starter rows: no package tests, flyers, gallery photos or doctor photos)
so it never overwrites a site that is already in use.
It uses the historical models, so later schema changes do not break it.
"""
import json
import shutil
from pathlib import Path

from django.conf import settings
from django.db import migrations
from django.db.models import ProtectedError

SEED = Path(__file__).resolve().parent.parent / 'seed'


def _in_use(apps):
    """True when staff have already added content: package tests, flyers, doctor photos or ClinicPhotos."""
    g = lambda name: apps.get_model('landingpage', name).objects
    return (g('PackageTest').exists() or g('ClinicPhoto').exists()
            or g('HealthPackage').exclude(ad_image_en='', ad_image_ar='').exists()
            or g('Doctor').exclude(photo='').exists())


def load(apps, schema_editor):
    data_file = SEED / 'landingpage_data.json'
    if not getattr(settings, 'LOAD_SEED_CONTENT', True) or not data_file.exists():
        return
    if _in_use(apps):
        return

    records = json.loads(data_file.read_text(encoding='utf-8'))

    # remove the starter rows of the earlier migrations (they would clash with the stored rows)
    pending = [m for m in apps.get_app_config('landingpage').get_models()]
    while pending:
        still = []
        for model in pending:
            try:
                model._default_manager.all().delete()
            except ProtectedError:
                still.append(model)
        if len(still) == len(pending):
            raise RuntimeError('Could not clear: ' + ', '.join(m.__name__ for m in still))
        pending = still

    m2m = []
    by_model = {}
    for rec in records:
        by_model.setdefault(rec['model'], []).append(rec)
    for label, recs in by_model.items():
        model = apps.get_model(label)
        objs = []
        for rec in recs:
            kwargs = {'pk': rec['pk']}
            for field in model._meta.concrete_fields:
                if field.primary_key or field.name not in rec['fields']:
                    continue
                value = rec['fields'][field.name]
                if field.remote_field is not None:
                    kwargs[field.attname] = None if value is None else field.target_field.to_python(value)
                else:
                    kwargs[field.name] = field.to_python(value)
            objs.append(model(**kwargs))
            for field in model._meta.many_to_many:
                if field.name in rec['fields']:
                    m2m.append((model, rec['pk'], field.name, rec['fields'][field.name]))
        model._default_manager.bulk_create(objs)
    for model, pk, name, ids in m2m:
        getattr(model._default_manager.get(pk=pk), name).set(ids)

    # photos: copy only what is not there yet
    files = SEED / 'files'
    if files.is_dir():
        for src in files.rglob('*'):
            if src.is_file():
                dest = Path(settings.MEDIA_ROOT) / src.relative_to(files)
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0029_insurance_logo_help')]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]

from django.db import migrations


def seed(apps, schema_editor):
    apps.get_model('landingpage', 'ReviewsSummary').objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0019_reviews_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

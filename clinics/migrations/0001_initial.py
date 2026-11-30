import django.db.models.deletion
from django.apps import apps as global_apps
from django.conf import settings
from django.db import migrations, models


def create_table_if_missing(apps, schema_editor):
    model = global_apps.get_model('clinics', 'ClinicProfile')
    tables = set(schema_editor.connection.introspection.table_names())
    if model._meta.db_table not in tables:
        schema_editor.create_model(model)


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('authentication', '0001_initial'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='ClinicProfile',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('clinic_name', models.CharField(max_length=140)),
                        ('contact_name', models.CharField(blank=True, max_length=120)),
                        ('phone', models.CharField(blank=True, max_length=24)),
                        ('city', models.CharField(blank=True, max_length=80)),
                        ('licence_number', models.CharField(blank=True, max_length=60)),
                        ('is_verified', models.BooleanField(default=False)),
                        ('created_at', models.DateTimeField(auto_now_add=True)),
                        ('verification_status', models.CharField(choices=[('Pending', 'Pending'), ('Verified', 'Verified'), ('Rejected', 'Rejected')], default='Pending', max_length=10)),
                        ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='clinic_profile', to=settings.AUTH_USER_MODEL)),
                    ],
                    options={
                        'ordering': ['clinic_name'],
                        'db_table': 'accounts_clinicprofile',
                    },
                ),
            ],
            database_operations=[
                migrations.RunPython(create_table_if_missing, migrations.RunPython.noop),
            ],
        ),
    ]

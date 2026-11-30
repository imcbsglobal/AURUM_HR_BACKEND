import django.db.models.deletion
from django.apps import apps as global_apps
from django.conf import settings
from django.db import migrations, models


def create_table_if_missing(apps, schema_editor):
    model = global_apps.get_model('candidates', 'CandidateProfile')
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
                    name='CandidateProfile',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('full_name', models.CharField(max_length=120)),
                        ('phone', models.CharField(blank=True, max_length=24)),
                        ('specialty', models.CharField(blank=True, max_length=80)),
                        ('registration_number', models.CharField(blank=True, max_length=60)),
                        ('experience_years', models.PositiveSmallIntegerField(default=0)),
                        ('is_verified', models.BooleanField(default=False)),
                        ('created_at', models.DateTimeField(auto_now_add=True)),
                        ('education', models.TextField(blank=True)),
                        ('skills', models.TextField(blank=True)),
                        ('location', models.CharField(blank=True, max_length=120)),
                        ('summary', models.TextField(blank=True)),
                        ('resume', models.FileField(blank=True, upload_to='resumes/')),
                        ('resume_name', models.CharField(blank=True, max_length=200)),
                        ('resume_uploaded_at', models.DateTimeField(blank=True, null=True)),
                        ('resume_suggestions', models.JSONField(blank=True, default=dict)),
                        ('details_confirmed', models.BooleanField(default=False)),
                        ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='candidate_profile', to=settings.AUTH_USER_MODEL)),
                    ],
                    options={
                        'ordering': ['full_name'],
                        'db_table': 'accounts_candidateprofile',
                    },
                ),
            ],
            database_operations=[
                migrations.RunPython(create_table_if_missing, migrations.RunPython.noop),
            ],
        ),
    ]

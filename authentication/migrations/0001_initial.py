import authentication.models
import django.contrib.auth.validators
from django.apps import apps as global_apps
import django.utils.timezone
from django.db import migrations, models


def create_tables_if_missing(apps, schema_editor):
    model = global_apps.get_model('authentication', 'User')
    tables = set(schema_editor.connection.introspection.table_names())
    if model._meta.db_table not in tables:
        schema_editor.create_model(model)
    tables = set(schema_editor.connection.introspection.table_names())
    for field in model._meta.many_to_many:
        through = field.remote_field.through
        if through._meta.db_table not in tables:
            schema_editor.create_model(through)


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='User',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('password', models.CharField(max_length=128, verbose_name='password')),
                        ('last_login', models.DateTimeField(blank=True, null=True, verbose_name='last login')),
                        ('is_superuser', models.BooleanField(default=False, help_text='Designates that this user has all permissions without explicitly assigning them.', verbose_name='superuser status')),
                        ('username', models.CharField(error_messages={'unique': 'A user with that username already exists.'}, help_text='Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only.', max_length=150, unique=True, validators=[django.contrib.auth.validators.UnicodeUsernameValidator()], verbose_name='username')),
                        ('first_name', models.CharField(blank=True, max_length=150, verbose_name='first name')),
                        ('last_name', models.CharField(blank=True, max_length=150, verbose_name='last name')),
                        ('email', models.EmailField(blank=True, max_length=254, verbose_name='email address')),
                        ('is_staff', models.BooleanField(default=False, help_text='Designates whether the user can log into this admin site.', verbose_name='staff status')),
                        ('is_active', models.BooleanField(default=True, help_text='Designates whether this user should be treated as active. Unselect this instead of deleting accounts.', verbose_name='active')),
                        ('date_joined', models.DateTimeField(default=django.utils.timezone.now, verbose_name='date joined')),
                        ('role', models.CharField(choices=[('operations', 'AURUM operations'), ('clinic', 'Clinic'), ('candidate', 'Candidate')], default='candidate', max_length=20)),
                        ('google_sub', models.CharField(blank=True, max_length=80, null=True, unique=True)),
                        ('avatar_url', models.URLField(blank=True)),
                        ('email_verified', models.BooleanField(default=False)),
                        ('groups', models.ManyToManyField(blank=True, db_table='accounts_user_groups', help_text='The groups this user belongs to.', related_name='aurum_user_set', related_query_name='aurum_user', to='auth.group', verbose_name='groups')),
                        ('user_permissions', models.ManyToManyField(blank=True, db_table='accounts_user_user_permissions', help_text='Specific permissions for this user.', related_name='aurum_user_set', related_query_name='aurum_user', to='auth.permission', verbose_name='user permissions')),
                    ],
                    options={
                        'ordering': ['-date_joined'],
                        'db_table': 'accounts_user',
                    },
                    managers=[
                        ('objects', authentication.models.UserManager()),
                    ],
                ),
            ],
            database_operations=[
                migrations.RunPython(create_tables_if_missing, migrations.RunPython.noop),
            ],
        ),
    ]

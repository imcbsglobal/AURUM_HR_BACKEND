from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clinics', '0006_clinicprofile_address'),
    ]

    operations = [
        migrations.AddField(
            model_name='vacancy',
            name='expiry_date',
            field=models.DateField(blank=True, null=True),
        ),
    ]

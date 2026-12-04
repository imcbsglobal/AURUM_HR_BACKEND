from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('clinics', '0002_vacancy'),
    ]

    operations = [
        migrations.AddField(
            model_name='clinicprofile',
            name='rejection_reason',
            field=models.TextField(blank=True),
        ),
    ]

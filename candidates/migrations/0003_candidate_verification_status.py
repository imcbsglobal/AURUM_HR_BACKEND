from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('candidates', '0002_savedjob'),
    ]

    operations = [
        migrations.AddField(
            model_name='candidateprofile',
            name='verification_status',
            field=models.CharField(
                choices=[('Pending', 'Pending'), ('Verified', 'Verified'), ('Rejected', 'Rejected')],
                default='Pending',
                max_length=10,
            ),
        ),
    ]

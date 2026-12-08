from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('clinics', '0007_vacancy_expiry_date'),
    ]

    operations = [
        migrations.AddField(
            model_name='clinicprofile',
            name='operations_managed',
            field=models.BooleanField(
                default=False,
                help_text='Created manually by AURUM operations and editable from the operations console.',
            ),
        ),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('candidates', '0003_candidate_verification_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='candidateprofile',
            name='operations_managed',
            field=models.BooleanField(
                default=False,
                help_text='Created manually by AURUM operations and editable from the operations console.',
            ),
        ),
    ]

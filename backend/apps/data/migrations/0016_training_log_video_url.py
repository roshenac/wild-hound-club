import apps.core.db.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0015_remove_monthly_skill_setting")]

    operations = [
        migrations.AddField(
            model_name="traininglog",
            name="video_url",
            field=models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default=""),
        ),
    ]

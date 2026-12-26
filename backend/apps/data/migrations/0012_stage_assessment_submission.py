import apps.core.db.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0011_receipt_delivery")]
    operations = [
        migrations.AddField(
            model_name="stageprogress",
            name="submission_method",
            field=models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default=""),
        ),
        migrations.AddField(
            model_name="stageprogress",
            name="video_url",
            field=models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default=""),
        ),
    ]

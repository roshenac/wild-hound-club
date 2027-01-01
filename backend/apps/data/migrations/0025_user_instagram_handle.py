import apps.core.db.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0024_community_events")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="instagram_handle",
            field=models.CharField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default="", max_length=30),
        ),
    ]

import apps.core.db.fields
import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0016_training_log_video_url")]

    operations = [
        migrations.CreateModel(
            name="DogPackingChecklist",
            fields=[
                ("dog", models.OneToOneField(db_column="dog_id", on_delete=apps.core.db.fields.DB_CASCADE, primary_key=True, related_name="+", serialize=False, to="data.dog")),
                ("checked", django.contrib.postgres.fields.ArrayField(base_field=models.TextField(), blank=True, db_default=apps.core.db.fields.DbSQL("'{}'"))),
                ("updated_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"db_table": "dog_packing_checklists"},
        ),
    ]

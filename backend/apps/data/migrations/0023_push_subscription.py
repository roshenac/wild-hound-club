from django.db import migrations, models
from django.utils import timezone

import apps.core.db.fields
import apps.data.private


class Migration(migrations.Migration):
    dependencies = [
        ("data", "0022_skill_unlock_price_099"),
    ]

    operations = [
        migrations.CreateModel(
            name="PushSubscription",
            fields=[
                ("id", apps.core.db.fields.UUIDStrField(db_default=apps.core.db.fields.DbSQL("gen_random_uuid()"), default=apps.core.db.fields.new_uuid, editable=False, primary_key=True, serialize=False)),
                ("endpoint_hash", models.CharField(max_length=64, unique=True)),
                ("endpoint", apps.data.private.PrivateTextField()),
                ("keys", apps.data.private.PrivateTextField()),
                ("created_at", models.DateTimeField(blank=True, db_default=apps.core.db.fields.DbSQL("now()"), default=timezone.now)),
                ("user", models.ForeignKey(db_column="user_id", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.user")),
            ],
            options={"db_table": "push_subscriptions"},
        ),
        migrations.AddIndex(
            model_name="pushsubscription",
            index=models.Index(fields=["user"], name="ix_push_subscriptions_user"),
        ),
    ]

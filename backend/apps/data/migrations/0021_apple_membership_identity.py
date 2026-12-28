from django.db import migrations, models

import apps.core.db.fields


def mark_existing_stripe_memberships(apps, schema_editor):
    User = apps.get_model("data", "User")
    User.objects.filter(stripe_subscription_id__isnull=False, membership_provider="none").update(membership_provider="stripe")


class Migration(migrations.Migration):
    dependencies = [("data", "0020_membership_price_15")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="membership_provider",
            field=models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("'none'"), default="none"),
        ),
        migrations.AddField(
            model_name="user",
            name="apple_app_account_token",
            field=models.UUIDField(blank=True, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="user",
            name="apple_original_transaction_id",
            field=models.TextField(blank=True, null=True, unique=True),
        ),
        migrations.RunPython(mark_existing_stripe_memberships, migrations.RunPython.noop),
    ]

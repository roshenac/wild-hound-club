from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0008_account_access")]
    operations = [
        migrations.AddField(
            model_name="user", name="delete_club_identity",
            field=models.BooleanField(default=False, db_default=False, editable=False),
        ),
    ]

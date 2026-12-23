from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0005_invitation_expiry")]
    operations = [
        migrations.AddField(
            model_name="user",
            name="access_state",
            field=models.CharField(max_length=24, default="active", db_default="active"),
        ),
    ]

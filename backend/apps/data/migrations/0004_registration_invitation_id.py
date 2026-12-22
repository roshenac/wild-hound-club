from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0003_authentik_identity")]

    operations = [
        migrations.AddField(
            model_name="registrationrequest",
            name="authentik_invitation_id",
            field=models.UUIDField(editable=False, null=True),
        ),
    ]

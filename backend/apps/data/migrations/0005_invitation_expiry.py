from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0004_registration_invitation_id")]

    operations = [
        migrations.AddField(
            model_name="registrationrequest",
            name="invitation_expires_at",
            field=models.DateTimeField(editable=False, null=True),
        ),
    ]

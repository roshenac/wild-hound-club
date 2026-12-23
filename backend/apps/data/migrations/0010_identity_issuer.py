from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0009_deletion_scope")]
    operations = [
        migrations.AddField(model_name="authentikidentity", name="issuer",
                            field=models.TextField(default="", blank=True, editable=False)),
    ]

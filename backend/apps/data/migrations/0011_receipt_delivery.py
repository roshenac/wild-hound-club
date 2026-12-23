from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0010_identity_issuer")]
    operations = [
        migrations.AddField(model_name="paymenttransaction", name="receipt_due",
                            field=models.DateTimeField(null=True, blank=True, db_index=True)),
        migrations.AddField(model_name="paymenttransaction", name="receipt_sent",
                            field=models.DateTimeField(null=True, blank=True)),
        migrations.AddField(model_name="paymenttransaction", name="receipt_attempts",
                            field=models.PositiveSmallIntegerField(default=0, db_default=0)),
    ]

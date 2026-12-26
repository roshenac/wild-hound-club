from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("data", "0012_stage_assessment_submission")]
    operations = [
        migrations.AddField(model_name="event", name="lat", field=models.FloatField(blank=True, null=True)),
        migrations.AddField(model_name="event", name="lng", field=models.FloatField(blank=True, null=True)),
    ]

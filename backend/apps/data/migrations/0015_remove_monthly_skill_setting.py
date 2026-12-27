from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("data", "0014_assessment_waitlist")]

    operations = [
        migrations.RunSQL(
            sql="UPDATE app_config SET value = value - 'monthly_skill_slug', updated_at = now() WHERE key = 'main'",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]

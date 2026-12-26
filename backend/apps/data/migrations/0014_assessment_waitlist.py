import apps.core.db.fields
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [("data", "0013_event_coordinates")]

    operations = [
        migrations.CreateModel(
            name="AssessmentWaitlistEntry",
            fields=[
                ("id", apps.core.db.fields.UUIDStrField(db_default=apps.core.db.fields.DbSQL("gen_random_uuid()"), default=apps.core.db.fields.new_uuid, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(blank=True, db_default=apps.core.db.fields.DbSQL("now()"), default=django.utils.timezone.now)),
                ("dog", models.ForeignKey(db_column="dog_id", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.dog")),
                ("owner", models.ForeignKey(db_column="owner_id", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.user")),
                ("skill_slug", apps.core.db.fields.CascadeUpdateForeignKey(db_column="skill_slug", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.skill")),
            ],
            options={"db_table": "assessment_waitlist_entries"},
        ),
        migrations.AddConstraint(
            model_name="assessmentwaitlistentry",
            constraint=models.UniqueConstraint(fields=("dog", "skill_slug"), name="uq_assess_waitlist_dog_skill"),
        ),
        migrations.AddIndex(
            model_name="assessmentwaitlistentry",
            index=models.Index(fields=["skill_slug", "created_at"], name="ix_assess_waitlist_skill_at"),
        ),
    ]

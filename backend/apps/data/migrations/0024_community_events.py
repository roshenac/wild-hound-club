import apps.core.db.constraints
import apps.core.db.fields
import django.utils.timezone
from django.db import migrations, models


def set_default_walk_price(apps, schema_editor):
    schema_editor.execute("UPDATE app_config SET value = jsonb_set(value, '{walk_price_gbp}', '10'::jsonb, true) WHERE key = 'main'")


class Migration(migrations.Migration):
    dependencies = [("data", "0023_push_subscription")]

    operations = [
        migrations.RunPython(set_default_walk_price, migrations.RunPython.noop),
        migrations.AddField("event", "source", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("'official'"), default="official")),
        migrations.AddField("event", "distance_km", models.FloatField(blank=True, null=True)),
        migrations.AddField("event", "difficulty", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default="")),
        migrations.AddField("event", "dog_suitability", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default="")),
        migrations.AddField("event", "lead_requirements", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default="")),
        migrations.AddField("event", "price_pence", models.IntegerField(blank=True, null=True)),
        migrations.RemoveConstraint("event", "ck_events_kind"),
        migrations.AddConstraint("event", apps.core.db.constraints.RawCheck(sql="kind IN ('walk','assessment','workshop')", name="ck_events_kind")),
        migrations.AddConstraint("event", apps.core.db.constraints.RawCheck(sql="source IN ('official','community')", name="ck_events_source")),
        migrations.AddConstraint("event", apps.core.db.constraints.RawCheck(sql="price_pence IS NULL OR price_pence >= 0", name="ck_events_price_pence")),
        migrations.RemoveConstraint("eventbooking", "ck_event_bookings_kind"),
        migrations.AddConstraint("eventbooking", apps.core.db.constraints.RawCheck(sql="kind IN ('walk','assessment','workshop')", name="ck_event_bookings_kind")),
        migrations.RemoveConstraint("paymenttransaction", "ck_payment_transactions_kind"),
        migrations.AddConstraint("paymenttransaction", apps.core.db.constraints.RawCheck(sql="kind IN ('membership','skill_unlock','shop','walk','assessment','workshop')", name="ck_payment_transactions_kind")),
        migrations.CreateModel(
            name="EventReport",
            fields=[
                ("id", apps.core.db.fields.UUIDStrField(db_default=apps.core.db.fields.DbSQL("gen_random_uuid()"), default=apps.core.db.fields.new_uuid, primary_key=True, serialize=False)),
                ("reason", models.TextField()),
                ("details", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("''"), default="")),
                ("status", models.TextField(blank=True, db_default=apps.core.db.fields.DbSQL("'open'"), default="open")),
                ("created_at", models.DateTimeField(blank=True, db_default=apps.core.db.fields.DbSQL("now()"), default=django.utils.timezone.now)),
                ("event", models.ForeignKey(db_column="event_id", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.event")),
                ("reporter", models.ForeignKey(db_column="reporter_id", db_index=False, on_delete=apps.core.db.fields.DB_CASCADE, related_name="+", to="data.user")),
            ],
            options={"db_table": "event_reports"},
        ),
        migrations.AddConstraint("eventreport", models.UniqueConstraint(fields=("event", "reporter"), name="uq_event_report_reporter")),
        migrations.AddIndex("eventreport", models.Index(fields=["status", "created_at"], name="ix_event_reports_status_created")),
    ]

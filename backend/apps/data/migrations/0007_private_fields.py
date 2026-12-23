"""Atomically encrypt existing data using the historical plain-text model state."""
from django.db import migrations, models

from apps.core.db.fields import DbSQL
from apps.data.private import CHECK, PrivateTextField, decrypt, encrypt, initialise_key

FIELDS = {
    "EmergencyPlan": "vet_name vet_phone ice_name ice_phone route parking grid_ref dog_notes finish_time",
    "MedicalCard": "microchip owner_phone insurer policy_no allergies medication conditions",
}


def convert(apps, editor, transform):
    for name, fields in FIELDS.items():
        rows = apps.get_model("data", name).objects.using(editor.connection.alias)
        for obj in rows.select_for_update().order_by("pk").iterator(chunk_size=200):
            changes = {f: transform(getattr(obj, f)) for f in fields.split() if getattr(obj, f)}
            if changes:
                rows.filter(pk=obj.pk).update(**changes)


def forwards(apps, editor):
    initialise_key()
    apps.get_model("data", "MemberKeyCheck").objects.using(editor.connection.alias).create(id=1, marker=CHECK)
    convert(apps, editor, encrypt)


def backwards(apps, editor):
    # A freshly flushed, empty database may have no marker. Never bypass it for stored data.
    if not any(apps.get_model("data", name).objects.using(editor.connection.alias).exists() for name in FIELDS):
        return
    if apps.get_model("data", "MemberKeyCheck").objects.using(editor.connection.alias).get(id=1).marker != CHECK:
        raise RuntimeError("Missing member key check")
    convert(apps, editor, decrypt)


class Migration(migrations.Migration):
    dependencies = [("data", "0006_member_access")]
    operations = [
        migrations.CreateModel(name="MemberKeyCheck", fields=[
            ("id", models.PositiveSmallIntegerField(primary_key=True, serialize=False)),
            ("marker", PrivateTextField()),
        ], options={"db_table": "member_key_check"}),
        migrations.RunPython(forwards, backwards),
        # Same SQL text columns and empty defaults. Only the ORM representation changes.
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.AlterField(model_name=model.lower(), name=field,
                                  field=PrivateTextField(default="", db_default=DbSQL("''"), blank=True))
            for model, fields in FIELDS.items() for field in fields.split()
        ]),
    ]

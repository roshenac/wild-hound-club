import apps.core.db.fields
from django.contrib.postgres.fields import ArrayField
from django.db import migrations, models


def include_existing_dogs(apps, schema_editor):
    Profile = apps.get_model("data", "PackProfile")
    Dog = apps.get_model("data", "Dog")
    for profile in Profile.objects.all().iterator():
        profile.included_dog_ids = list(Dog.objects.filter(owner_id=profile.user_id).values_list("id", flat=True))
        profile.save(update_fields=["included_dog_ids"])


class Migration(migrations.Migration):
    dependencies = [("data", "0018_human_owned_rewards")]

    operations = [
        migrations.AddField(
            model_name="packprofile",
            name="included_dog_ids",
            field=ArrayField(
                base_field=models.TextField(),
                blank=True,
                db_default=apps.core.db.fields.DbSQL("'{}'"),
            ),
        ),
        migrations.RunPython(include_existing_dogs, migrations.RunPython.noop),
    ]

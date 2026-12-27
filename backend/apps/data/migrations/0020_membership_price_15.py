from django.db import migrations


def update_default_membership_price(apps, schema_editor):
    AppConfig = apps.get_model("data", "AppConfig")
    for config in AppConfig.objects.filter(key="main").only("pk", "value").iterator():
        value = dict(config.value or {})
        if value.get("membership_price_gbp") == 35 or value.get("membership_price_gbp") == 35.0:
            value["membership_price_gbp"] = 15.0
            config.value = value
            config.save(update_fields=["value"])


class Migration(migrations.Migration):
    dependencies = [("data", "0019_pack_profile_dogs")]

    operations = [migrations.RunPython(update_default_membership_price, migrations.RunPython.noop)]

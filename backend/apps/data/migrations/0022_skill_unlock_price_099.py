from django.db import migrations


def update_skill_unlock_price(apps, schema_editor):
    AppConfig = apps.get_model("data", "AppConfig")
    for config in AppConfig.objects.filter(key="main").only("pk", "value").iterator():
        value = dict(config.value or {})
        value["skill_unlock_price_gbp"] = 0.99
        config.value = value
        config.save(update_fields=["value"])


class Migration(migrations.Migration):
    dependencies = [("data", "0021_apple_membership_identity")]

    operations = [migrations.RunPython(update_skill_unlock_price, migrations.RunPython.noop)]

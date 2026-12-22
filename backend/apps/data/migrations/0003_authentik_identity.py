# Generated for Authentik OIDC subject mapping.
import apps.core.db.fields
import django.conf
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0002_registration_request'),
        migrations.swappable_dependency(django.conf.settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='AuthentikIdentity',
            fields=[
                ('subject', models.TextField(primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(blank=True, db_default=apps.core.db.fields.DbSQL('now()'), default=django.utils.timezone.now)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='authentik_identity', to=django.conf.settings.AUTH_USER_MODEL)),
            ],
            options={'db_table': 'authentik_identities'},
        ),
    ]

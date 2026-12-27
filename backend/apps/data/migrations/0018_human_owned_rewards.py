import apps.core.db.fields
from django.db import migrations, models


def consolidate_human_claims_and_membership_points(apps, schema_editor):
    Claim = apps.get_model("data", "RewardClaim")
    Points = apps.get_model("data", "PointsEntry")
    Achievement = apps.get_model("data", "Achievement")

    status_priority = {"fulfilled": 5, "dispatched": 4, "processing": 3, "requested": 2, "cancelled": 1}
    grouped = {}
    for claim in Claim.objects.all().order_by("created_at"):
        grouped.setdefault((claim.owner_id, claim.milestone_key_id), []).append(claim)
    for claims in grouped.values():
        if len(claims) < 2:
            continue
        keep = max(claims, key=lambda item: (status_priority.get(item.status, 0), item.created_at))
        Claim.objects.filter(id__in=[item.id for item in claims if item.id != keep.id]).delete()

    # Reward claims now live with the person's rewards rather than in a dog's passport.
    Achievement.objects.filter(key__startswith="reward:").delete()

    memberships = {}
    for entry in Points.objects.filter(source_key__startswith="membership:").order_by("created_at"):
        memberships.setdefault(entry.owner_id, []).append(entry)
    for owner_id, entries in memberships.items():
        keep = entries[0]
        Points.objects.filter(id__in=[item.id for item in entries[1:]]).delete()
        if keep.source_key != f"membership:{owner_id}":
            keep.source_key = f"membership:{owner_id}"
            keep.save(update_fields=["source_key"])


class Migration(migrations.Migration):
    dependencies = [("data", "0017_dog_packing_checklist")]

    operations = [
        migrations.RemoveConstraint(
            model_name="rewardclaim",
            name="uq_reward_claims_dog_id_milestone_key",
        ),
        migrations.RemoveIndex(
            model_name="pointsentry",
            name="ix_points_ledger_dog_created",
        ),
        migrations.AlterField(
            model_name="pointsentry",
            name="dog",
            field=models.ForeignKey(
                blank=True,
                db_column="dog_id",
                db_index=False,
                null=True,
                on_delete=apps.core.db.fields.DB_SET_NULL,
                related_name="+",
                to="data.dog",
            ),
        ),
        migrations.AlterField(
            model_name="rewardclaim",
            name="dog",
            field=models.ForeignKey(
                blank=True,
                db_column="dog_id",
                db_index=False,
                null=True,
                on_delete=apps.core.db.fields.DB_SET_NULL,
                related_name="+",
                to="data.dog",
            ),
        ),
        migrations.RunPython(consolidate_human_claims_and_membership_points, migrations.RunPython.noop),
        migrations.AddIndex(
            model_name="pointsentry",
            index=models.Index(fields=["owner", "-created_at"], name="ix_points_ledger_owner_created"),
        ),
        migrations.AddConstraint(
            model_name="rewardclaim",
            constraint=models.UniqueConstraint(
                fields=("owner", "milestone_key"),
                name="uq_reward_claims_owner_milestone_key",
            ),
        ),
    ]

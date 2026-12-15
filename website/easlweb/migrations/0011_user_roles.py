"""Replace the INTERNAL/EXTERNAL user_type values with the three EASL roles.

Old model: user_type (INTERNAL | EXTERNAL) was cosmetic; is_staff carried
the real authorisation (admin site + broad API powers).

New model: user_type (MANAGEMENT | STAFF | EXTERNAL) is the single
authorisation knob; User.save() derives is_staff / is_superuser from it.

Mapping:
- is_staff=True  -> MANAGEMENT   (old "Administrator": admin + broad powers)
- INTERNAL       -> STAFF        (ordinary EASL staff)
- EXTERNAL       -> EXTERNAL     (unchanged)
"""

from django.db import migrations, models


def forwards(apps, schema_editor):
    User = apps.get_model("easlweb", "User")
    User.objects.filter(is_staff=True).update(user_type="MANAGEMENT")
    User.objects.filter(is_staff=False, user_type="INTERNAL").update(
        user_type="STAFF"
    )


def backwards(apps, schema_editor):
    User = apps.get_model("easlweb", "User")
    User.objects.filter(user_type="MANAGEMENT").update(
        user_type="INTERNAL", is_staff=True, is_superuser=True
    )
    User.objects.filter(user_type="STAFF").update(user_type="INTERNAL")


class Migration(migrations.Migration):
    dependencies = [
        ("easlweb", "0010_alter_casenoteattachment_options"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.AlterField(
            model_name="user",
            name="user_type",
            field=models.CharField(
                choices=[
                    ("MANAGEMENT", "Management / Admin"),
                    ("STAFF", "EASL Staff"),
                    ("EXTERNAL", "External Clinician"),
                ],
                default="STAFF",
                max_length=10,
            ),
        ),
    ]

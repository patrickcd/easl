"""CaseNote.clients: m2m → single FK (issue #62).

A case note is now associated with exactly one client. Legacy notes that
listed several clients keep the first; notes with no client keep none.
"""

from django.db import migrations, models
import django.db.models.deletion


def pick_single_client(apps, schema_editor):
    CaseNote = apps.get_model("easlweb", "CaseNote")
    for note in CaseNote.objects.all():
        first = note.clients.order_by("pk").first()
        if first is not None:
            note.client_id = first.pk
            note.save(update_fields=["client"])


def restore_m2m(apps, schema_editor):
    # Reverse is best-effort only: links to the non-surviving clients of a
    # multi-client note are gone for good, so nothing is restored.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("easlweb", "0013_remove_casenote_category"),
    ]

    operations = [
        migrations.AddField(
            model_name="casenote",
            name="client",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="case_notes",
                to="easlweb.client",
            ),
        ),
        migrations.RunPython(pick_single_client, restore_m2m),
        migrations.RemoveField(
            model_name="casenote",
            name="clients",
        ),
    ]

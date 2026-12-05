import django.db.models.deletion
from django.db import migrations, models


def migrate_client_data(apps, schema_editor):
    """Copy existing single-client FK values into the new M2M fields."""
    TaskRecord = apps.get_model("easlweb", "TaskRecord")
    CaseNote = apps.get_model("easlweb", "CaseNote")

    for task in TaskRecord.objects.filter(client__isnull=False):
        task.clients.add(task.client_id)

    for note in CaseNote.objects.filter(client__isnull=False):
        note.clients.add(note.client_id)


class Migration(migrations.Migration):
    dependencies = [
        ("easlweb", "0003_casenoteattachment"),
    ]

    operations = [
        # 1. Add new M2M/project fields with temporary related_names
        migrations.AddField(
            model_name="taskrecord",
            name="clients",
            field=models.ManyToManyField(
                blank=True,
                related_name="task_records_m2m_temp",
                to="easlweb.client",
            ),
        ),
        migrations.AddField(
            model_name="casenote",
            name="project",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="case_notes_m2m_temp",
                to="easlweb.project",
            ),
        ),
        migrations.AddField(
            model_name="casenote",
            name="clients",
            field=models.ManyToManyField(
                blank=True,
                related_name="case_notes_m2m_temp",
                to="easlweb.client",
            ),
        ),
        # 2. Migrate existing data
        migrations.RunPython(
            migrate_client_data, reverse_code=migrations.RunPython.noop
        ),
        # 3. Drop old FK columns
        migrations.RemoveField(
            model_name="taskrecord",
            name="client",
        ),
        migrations.RemoveField(
            model_name="casenote",
            name="client",
        ),
    ]

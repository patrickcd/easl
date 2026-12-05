import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("easlweb", "0004_clients_m2m_and_project"),
    ]

    operations = [
        # Fix related_names – these are state-only changes (no DB ops needed).
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="taskrecord",
                    name="clients",
                    field=models.ManyToManyField(
                        blank=True,
                        related_name="task_records",
                        to="easlweb.client",
                    ),
                ),
                migrations.AlterField(
                    model_name="casenote",
                    name="project",
                    field=models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="case_notes",
                        to="easlweb.project",
                    ),
                ),
                migrations.AlterField(
                    model_name="casenote",
                    name="clients",
                    field=models.ManyToManyField(
                        blank=True,
                        related_name="case_notes",
                        to="easlweb.client",
                    ),
                ),
            ],
            database_operations=[],
        ),
    ]

import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from easlweb.models import (
    Borough,
    CaseNote,
    Client,
    Contract,
    Project,
    Target,
    TaskRecord,
    User,
)


class Command(BaseCommand):
    help = "Populates the database with dummy data for testing."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete all existing data before populating.",
        )
        parser.add_argument(
            "--keep-users",
            action="store_true",
            help="When clearing, preserve the User and Session tables so logins survive.",
        )

    def handle(self, *args, **options):
        fake = Faker()

        if options["clear"]:
            self._clear_database(keep_users=options["keep_users"])

        self.stdout.write("Generating dummy data... This may take a moment.")

        boroughs = self._create_boroughs(fake)
        contracts = self._create_contracts(fake)
        users = self._create_users(fake)
        projects = self._create_projects(fake, contracts, users)
        self._create_targets(fake, projects)
        clients = self._create_clients(fake, boroughs)
        task_records = self._create_task_records(fake, clients, projects, users)
        self._create_case_notes(fake, task_records, clients, users, projects)

        self.stdout.write(
            self.style.SUCCESS("Successfully populated database with dummy data.")
        )

    def _clear_database(self, keep_users=False):
        with transaction.atomic():
            self.stdout.write("Clearing existing data...")
            CaseNote.objects.all().delete()
            TaskRecord.objects.all().delete()
            Target.objects.all().delete()
            Project.objects.all().delete()
            Client.objects.all().delete()
            Contract.objects.all().delete()
            Borough.objects.all().delete()
            if not keep_users:
                User.objects.all().delete()
            self.stdout.write(self.style.SUCCESS("Database cleared."))

    def _create_boroughs(self, fake, count=5):
        boroughs = []
        for _ in range(count):
            b = Borough.objects.create(
                name=fake.city(), ordering_value=random.randint(1, 100)
            )
            boroughs.append(b)
        self.stdout.write(f"Created {len(boroughs)} boroughs.")
        return boroughs

    def _create_contracts(self, fake, count=3):
        contracts = []
        for _ in range(count):
            c = Contract.objects.create(
                name=fake.company() + " Support Contract",
                expectations=fake.paragraph(),
                is_gla_contract=fake.boolean(),
            )
            contracts.append(c)
        self.stdout.write(f"Created {len(contracts)} contracts.")
        return contracts

    def _create_users(self, fake, count=10):
        existing = list(User.objects.all())
        if existing:
            self.stdout.write(f"Reusing {len(existing)} existing users (keep-users).")
            return existing

        users = []
        admin_user = User.objects.create_superuser(
            username="admin",
            email_address="admin@easl.org.uk",
            password="password123",
            first_name="Admin",
            last_name="User",
        )
        users.append(admin_user)

        professions = [
            "Nurse",
            "Social Worker",
            "Psychiatrist",
            "Outreach Worker",
            "Housing Officer",
        ]
        unique_addresses = set()

        for _ in range(count):
            u_type = random.choice(
                [User.UserType.INTERNAL_STAFF, User.UserType.EXTERNAL_CLINICIAN]
            )
            username = fake.unique.user_name()
            email = fake.unique.email()

            if email in unique_addresses:
                continue
            unique_addresses.add(email)

            if email == "admin@easl.org.uk":
                email = f"staff_{random.randint(1, 999)}@{fake.free_email_domain()}"

            u = User.objects.create_user(
                username=username,
                email_address=email,
                password="password123",
                first_name=fake.first_name(),
                last_name=fake.last_name(),
                user_type=u_type,
                profession=random.choice(professions)
                if u_type == User.UserType.EXTERNAL_CLINICIAN
                else None,
                hours_per_week=random.randint(10, 40),
            )
            users.append(u)

        self.stdout.write(f"Created {len(users)} users.")
        return users

    def _create_projects(self, fake, contracts, users, count=5):
        projects = []
        for i in range(count):
            p = Project.objects.create(
                name=f"{fake.word().capitalize()} Outreach Project {i + 1}",
                contract=random.choice(contracts),
                lead_practitioner=random.choice(users),
                chain_borough_required=fake.boolean(),
            )
            projects.append(p)

        for p in projects:
            p.staff.add(*random.sample(users, k=min(len(users), random.randint(1, 3))))

        self.stdout.write(f"Created {len(projects)} projects.")
        return projects

    def _create_targets(self, fake, projects, per_project=2):
        targets = []
        for p in projects:
            for _ in range(per_project):
                t = Target.objects.create(
                    project=p,
                    name=f"Target {fake.word()}",
                    target_value=random.uniform(10, 100),
                    start_date=timezone.now().date(),
                    end_date=(timezone.now().date() + timezone.timedelta(days=90)),
                )
                targets.append(t)
        self.stdout.write(f"Created {len(targets)} targets.")
        return targets

    def _create_clients(self, fake, boroughs, count=20):
        clients = []
        for _ in range(count):
            is_confirmed = fake.boolean(chance_of_getting_true=70)
            if is_confirmed:
                c = Client.objects.create(
                    first_name=fake.first_name(),
                    last_name=fake.last_name(),
                    identity_status="confirmed",
                    dob=fake.date_of_birth(minimum_age=18, maximum_age=80),
                    borough=random.choice(boroughs),
                    chain_id=str(fake.random_int(min=1000, max=9999)),
                )
            else:
                c = Client.objects.create(
                    alias=f"{fake.color_name()} {fake.first_name()}",
                    identity_status="alias",
                    borough=random.choice(boroughs),
                    chain_id=None,
                )
            clients.append(c)
        self.stdout.write(f"Created {len(clients)} clients.")
        return clients

    def _create_task_records(self, fake, clients, projects, users, count=400):
        task_types = [t[0] for t in TaskRecord.TaskType.choices]
        interaction_types = [i[0] for i in TaskRecord.InteractionType.choices]
        session_choices = [s[0] for s in TaskRecord.SessionCount.choices if s[0] != "0"]
        task_records = []

        for _ in range(count):
            client = random.choice(clients)
            project = random.choice(projects)
            staff = random.choice(users)

            naive_date = fake.date_time_between(
                start_date="-18M", end_date="now"
            )

            # Mix explicit minutes and legacy session counts
            if random.random() > 0.3:
                duration_mins = random.randint(15, 240)
                sessions_taken = None
            else:
                sessions_taken = random.choice(session_choices)
                duration_mins = TaskRecord.SESSION_MINUTES.get(sessions_taken, 0)

            tr = TaskRecord.objects.create(
                project=project,
                staff=staff,
                date=timezone.make_aware(naive_date),
                task_type=random.choice(task_types),
                interaction_type=random.choice(interaction_types),
                details=fake.paragraph(),
                sessions_taken=sessions_taken,
                duration_mins=duration_mins,
                is_chargeable=fake.boolean(chance_of_getting_true=85),
            )
            # clients is M2M
            assigned_clients = random.sample(
                clients, k=min(len(clients), random.randint(1, 3))
            )
            tr.clients.set(assigned_clients)

            project_targets = Target.objects.filter(project=project)
            if project_targets.exists() and random.random() > 0.5:
                tr.target = random.choice(list(project_targets))
                tr.save()

            task_records.append(tr)

        self.stdout.write(f"Created {len(task_records)} task records.")
        return task_records

    def _create_case_notes(self, fake, task_records, clients, users, projects):
        note_categories = [n[0] for n in CaseNote.NoteCategory.choices]
        risk_levels = [r[0] for r in CaseNote.RiskLevel.choices]
        linked_count = 0

        # Only create Case Notes for specific Task Types
        for tr in task_records:
            if tr.task_type in (
                TaskRecord.TaskType.POST_INCIDENT,
                TaskRecord.TaskType.OTHER,
            ):
                cn = CaseNote.objects.create(
                    project=tr.project,
                    author=tr.staff,
                    task_record=tr,
                    category=random.choice(note_categories),
                    risk_level=random.choice(risk_levels),
                    content=fake.paragraph(nb_sentences=5),
                )
                # clients is M2M on CaseNote
                tr_clients = list(tr.clients.all())
                if tr_clients:
                    cn.clients.set(random.sample(
                        tr_clients, k=min(len(tr_clients), random.randint(1, 2))
                    ))
                linked_count += 1

        # Create standalone Case Notes (not linked to any Task Record)
        standalone_count = 40
        for _ in range(standalone_count):
            cn = CaseNote.objects.create(
                project=random.choice(projects),
                author=random.choice(users),
                task_record=None,
                category=random.choice(note_categories),
                risk_level=random.choice(risk_levels),
                content=fake.paragraph(nb_sentences=5),
            )
            cn.clients.set(random.sample(
                clients, k=min(len(clients), random.randint(1, 2))
            ))

        total = linked_count + standalone_count
        self.stdout.write(
            f"Created {total} case notes "
            f"({linked_count} linked to task records, {standalone_count} standalone)."
        )

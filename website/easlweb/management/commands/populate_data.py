import random
from datetime import timedelta

from auditlog.context import disable_auditlog
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from easlweb.models import (
    Borough,
    CaseNote,
    Client,
    Contract,
    Memo,
    Project,
    Target,
    TaskRecord,
    User,
)
from faker import Faker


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
        parser.add_argument(
            "--small",
            action="store_true",
            help=(
                "Seed a minimal dataset instead of full demo volume. Same code "
                "path, a few dozen rows — used by the test suite so the seeding "
                "regression tests don't pay for full-volume seeding."
            ),
        )

    def handle(self, *args, **options):
        # Seeding is fixture data, not user activity: don't flood the audit
        # log with actor-less entries for every created/deleted row.
        with disable_auditlog():
            fake = Faker()

            if options["clear"]:
                self._clear_database(keep_users=options["keep_users"])

            self.stdout.write("Generating dummy data... This may take a moment.")

            if options["small"]:
                counts = {
                    "boroughs": 3,
                    "contracts": 2,
                    "users": 1,
                    "projects": 2,
                    "clients": 6,
                    "tasks": 12,
                    "standalone_notes": 6,
                    "memos": 2,
                }
            else:
                counts = {
                    "boroughs": 5,
                    "contracts": 3,
                    "users": 10,
                    "projects": 5,
                    "clients": 20,
                    "tasks": 400,
                    "standalone_notes": 40,
                    "memos": 12,
                }

            boroughs = self._create_boroughs(fake, count=counts["boroughs"])
            contracts = self._create_contracts(fake, count=counts["contracts"])
            users = self._create_users(fake, count=counts["users"])
            projects = self._create_projects(
                fake, contracts, users, count=counts["projects"]
            )
            self._create_targets(fake, projects)
            clients = self._create_clients(fake, boroughs, count=counts["clients"])
            task_records = self._create_task_records(
                fake, clients, projects, users, count=counts["tasks"]
            )
            self._create_case_notes(
                fake,
                task_records,
                clients,
                users,
                projects,
                standalone_count=counts["standalone_notes"],
            )
            self._create_memos(fake, projects, users, count=counts["memos"])

            self.stdout.write(
                self.style.SUCCESS("Successfully populated database with dummy data.")
            )

    def _clear_database(self, keep_users=False):
        with transaction.atomic():
            self.stdout.write("Clearing existing data...")
            CaseNote.objects.all().delete()
            Memo.objects.all().delete()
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
            email="admin@easl.org.uk",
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
            # Mostly field staff, a few external clinicians. The seeded
            # admin user is MANAGEMENT via create_superuser.
            u_type = random.choices(
                [User.UserType.STAFF, User.UserType.EXTERNAL],
                weights=[70, 30],
            )[0]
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
                if u_type == User.UserType.EXTERNAL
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
            p.staff.add(  # ty: ignore[missing-attribute]  # reverse relation
                *random.sample(users, k=min(len(users), random.randint(1, 3)))
            )

        self.stdout.write(f"Created {len(projects)} projects.")
        return projects

    def _create_targets(self, fake, projects, per_project=2):
        """Spread target windows over the same ~18-month span as the task
        records.  Every project gets one already-finished target and one
        still-active one, so retrospective reporting (quarters, months-ago)
        and the current period all have targets to compare delivery
        against.  (Pinning every window to today -> today+90 leaves all
        past periods with zero targets, which is what target_progress.py
        filters on.)"""
        targets = []
        today = timezone.now().date()
        month = timedelta(days=30)

        for p in projects:
            for i in range(per_project):
                if i == 0:
                    # Finished: ended 1–15 months ago, ran for 3–9 months.
                    duration = random.randint(3, 9) * month
                    start = today - duration - random.randint(1, 15) * month
                else:
                    # Active: started 0–(duration-1) months ago, still running.
                    duration_m = random.randint(3, 12)
                    duration = duration_m * month
                    start = today - random.randint(0, duration_m - 1) * month
                t = Target.objects.create(
                    project=p,
                    name=f"Target {fake.word()}",
                    target_value=random.uniform(10, 100),
                    start_date=start,
                    end_date=start + duration,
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
            project = random.choice(projects)
            staff = random.choice(users)

            naive_date = fake.date_time_between(start_date="-18M", end_date="now")

            sessions_taken = random.choice(session_choices)

            tr = TaskRecord.objects.create(
                project=project,
                staff=staff,
                date=timezone.make_aware(naive_date),
                task_type=random.choice(task_types),
                interaction_type=random.choice(interaction_types),
                details=fake.paragraph(),
                sessions_taken=sessions_taken,
            )
            # clients is M2M
            assigned_clients = random.sample(
                clients, k=min(len(clients), random.randint(1, 3))
            )
            tr.clients.set(assigned_clients)

            task_records.append(tr)

        self.stdout.write(f"Created {len(task_records)} task records.")
        return task_records

    @staticmethod
    def _backdate_timestamp(note, when):
        """Stamp a CaseNote with an explicit point in time.

        ``timestamp`` is ``auto_now_add=True`` so it cannot be passed to
        ``create()``; without this every seeded note is dated "now" and
        drowns out the 18 months of task records in Recent Activity.
        """
        CaseNote.objects.filter(pk=note.pk).update(timestamp=when)

    def _create_case_notes(
        self, fake, task_records, clients, users, projects, standalone_count=40
    ):
        linked_count = 0
        now = timezone.now()

        # Only create Case Notes for specific Task Types. Each note is
        # timestamped shortly *after* its task (hours to a couple of days,
        # never in the future) so notes and task records interleave across
        # the whole 18-month window instead of every note landing at "now".
        for tr in task_records:
            if tr.task_type in (
                TaskRecord.TaskType.POST_INCIDENT,
                TaskRecord.TaskType.OTHER,
            ):
                # A note belongs to exactly one client: the first of the
                # task's clients, when the task has any.
                tr_clients = list(tr.clients.all())
                cn = CaseNote.objects.create(
                    project=tr.project,
                    author=tr.staff,
                    task_record=tr,
                    client=random.choice(tr_clients) if tr_clients else None,
                    content=fake.paragraph(nb_sentences=5),
                )
                self._backdate_timestamp(
                    cn,
                    min(tr.date + timedelta(hours=random.randint(1, 48)), now),
                )
                linked_count += 1

        # Create standalone Case Notes (not linked to any Task Record),
        # spread over the same 18-month span as the task records.
        for _ in range(standalone_count):
            cn = CaseNote.objects.create(
                project=random.choice(projects),
                author=random.choice(users),
                task_record=None,
                client=random.choice(clients),
                content=fake.paragraph(nb_sentences=5),
            )
            self._backdate_timestamp(
                cn,
                timezone.make_aware(
                    fake.date_time_between(start_date="-18M", end_date="now")
                ),
            )

        total = linked_count + standalone_count
        self.stdout.write(
            f"Created {total} case notes "
            f"({linked_count} linked to task records, {standalone_count} standalone)."
        )

    def _create_memos(self, fake, projects, users, count=12):
        """Project memos (issue #69), spread over the same 18-month span
        as the other seeded activity."""
        memos = []
        for _ in range(count):
            memo = Memo.objects.create(
                project=random.choice(projects),
                created_by=random.choice(users),
                title=fake.sentence(nb_words=5).rstrip(".")[:150],
                content=fake.paragraph(nb_sentences=8),
            )
            when = timezone.make_aware(
                fake.date_time_between(start_date="-18M", end_date="now")
            )
            # created_at is auto_now_add: backdate explicitly like CaseNote
            # timestamps so seeded memos interleave with real activity.
            Memo.objects.filter(pk=memo.pk).update(created_at=when)
            memos.append(memo)
        self.stdout.write(f"Created {len(memos)} memos.")
        return memos

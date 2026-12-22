"""Merging duplicate Client records.

Used by the Django admin (see ``ClientAdmin.merge_selected``) to consolidate
two or more duplicate client records into a single surviving record:

* the surviving record keeps its identity — its id/sqid, URLs and history;
* every related object (task records, case notes, ...) that points at a
  duplicate is re-pointed at the surviving record;
* for each client field whose value differs between the records, the
  operator chooses which record's value survives;
* the duplicates are deleted, and the merge is audited: admin history
  entries (``django.contrib.admin.models.LogEntry``) plus django-auditlog
  entries attributed to the acting user and tagged with merge context.
  The m2m link moves are counted in that context rather than logged
  individually — one auditlog entry per transferred task/note would be
  pure noise.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from auditlog.context import disable_auditlog, set_extra_data
from django import forms
from django.contrib.admin.models import CHANGE, DELETION, LogEntry
from django.db import transaction
from django.db.models import ManyToManyRel, ManyToOneRel, OneToOneRel

from .models import Client, User

# Client fields the operator may arbitrate during a merge. Everything else
# (id, sqid, ...) is inherited from the surviving record as-is.
MERGEABLE_FIELDS: tuple[str, ...] = (
    "first_name",
    "last_name",
    "alias",
    "identity_status",
    "dob",
    "identifying_features",
    "borough",
    "chain_id",
)

FIELD_LABELS: dict[str, str] = {
    "first_name": "First name",
    "last_name": "Last name",
    "alias": "Alias",
    "identity_status": "Identity status",
    "dob": "Date of birth",
    "identifying_features": "Identifying features",
    "borough": "Borough",
    "chain_id": "Chain ID",
}

BLANK = "—"


def field_label(field_name: str) -> str:
    """Human-readable label for a mergeable client field."""
    return FIELD_LABELS[field_name]


def display_value(client: Client, field_name: str) -> str:
    """Human-readable value of a field on a record; ``BLANK`` when unset."""
    value = getattr(client, field_name)
    if value is None or value == "":
        return BLANK
    if field_name == "identity_status":
        return client.get_identity_status_display()
    if field_name == "borough":
        return str(value)
    if field_name == "dob":
        return value.isoformat()
    return str(value)


def record_label(client: Client) -> str:
    """Identify a record by display name plus its public sqid."""
    return f"{client.display_name} [{client.sqid}]"


def related_summary(client: Client) -> str:
    """Counts of linked records, e.g. "2 task records, 1 case note"."""
    parts: list[str] = []
    for rel in Client._meta.related_objects:
        accessor = rel.get_accessor_name()
        if isinstance(rel, ManyToManyRel) and accessor:
            count = getattr(client, accessor).count()
            if count:
                meta = rel.related_model._meta
                name = meta.verbose_name if count == 1 else meta.verbose_name_plural
                parts.append(f"{count} {name}")
    return ", ".join(parts) if parts else "no linked records"


class ClientMergeForm(forms.Form):
    """Intermediate-page form for the admin "merge selected clients" action.

    Built dynamically for the set of records being merged:

    * ``primary`` — which record survives. No default: this is the critical
      decision of the whole merge;
    * ``field_<name>`` — for each field whose value differs between the
      records, which record's value to keep. Defaults to the first record
      that actually has a value, so data is never silently lost to a blank.
    """

    def __init__(self, clients: Iterable[Client], *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.clients: list[Client] = list(clients)
        self.fields["primary"] = forms.TypedChoiceField(
            coerce=int,
            widget=forms.RadioSelect,
            label="Surviving record",
            choices=[
                (c.pk, f"{record_label(c)} ({related_summary(c)})")
                for c in self.clients
            ],
        )
        for field_name in MERGEABLE_FIELDS:
            values = [display_value(c, field_name) for c in self.clients]
            if len(set(values)) < 2:
                continue  # identical everywhere — nothing to arbitrate
            # Radio choice labels are the bare values: the record identity
            # comes from the table column header in the intermediate page.
            self.fields[f"field_{field_name}"] = forms.TypedChoiceField(
                coerce=int,
                widget=forms.RadioSelect,
                label=field_label(field_name),
                choices=[(c.pk, value) for c, value in zip(self.clients, values)],
                initial=next(
                    (c.pk for c, value in zip(self.clients, values) if value != BLANK),
                    None,
                ),
            )


@transaction.atomic
def merge_clients(
    *,
    primary: Client,
    duplicates: Sequence[Client],
    field_sources: Mapping[str, Client],
    user: User,
) -> Client:
    """Merge ``duplicates`` into ``primary`` in a single transaction.

    ``field_sources`` maps mergeable field names to the record whose value
    should survive; fields not mentioned keep the primary's value. Related
    objects are re-pointed at ``primary``, the duplicates are deleted, and
    audit records are written for every affected record:

    * django-auditlog entries are attributed to ``user`` and tagged with
      merge context in ``additional_data`` — a single field-diff entry on
      the surviving record and a delete entry per duplicate. The m2m link
      moves are deliberately NOT logged per relationship (one entry per
      transferred task/note would be noise); their counts are part of the
      merge context instead.
    * admin ``LogEntry`` records keep a human-readable merge narrative in
      the admin history of each record.
    """
    # 1. Re-point every related object at the surviving record, with
    #    auditlog disabled (see the docstring above): the moves are
    #    mechanical bookkeeping of the merge.
    with disable_auditlog():
        relinked = _relink_to_primary(primary, duplicates)

    merge_context = {
        "actor": user,
        "additional_data": {
            "merge": {
                "surviving_record": primary.sqid,
                "merged_records": [dup.sqid for dup in duplicates],
                **{
                    f"relinked_{name.replace(' ', '_')}": count
                    for name, count in sorted(relinked.items())
                },
            }
        },
    }
    # 2. Field consolidation and deletions are the audited core of the
    #    merge: attributed to `user` and tagged with the merge context,
    #    even when called outside a request (scripts, tests).
    with set_extra_data(merge_context):
        return _merge_clients(
            primary=primary,
            duplicates=duplicates,
            field_sources=field_sources,
            user=user,
            relinked=relinked,
        )


def _merge_clients(
    primary: Client,
    duplicates: Sequence[Client],
    field_sources: Mapping[str, Client],
    user: User,
    relinked: Mapping[str, int],
) -> Client:
    """Audited core of :func:`merge_clients` (field values and deletions)."""
    # 3. Consolidate the chosen field values onto the surviving record.
    changed_fields: list[str] = []
    for field_name in MERGEABLE_FIELDS:
        source = field_sources.get(field_name)
        if source is None or source.pk == primary.pk:
            continue
        setattr(primary, field_name, getattr(source, field_name))
        changed_fields.append(field_label(field_name))
    if changed_fields:
        primary.save()

    # 4. Leave an audit trail in the admin history of every record. The
    #    DELETION entries must be written while the duplicates still exist
    #    (log_actions derives the object repr from the live instances).
    fields_note = f" (fields: {', '.join(changed_fields)})" if changed_fields else ""
    links_note = f"; relinked {_relinked_note(relinked)}" if relinked else ""
    duplicate_reprs = [str(dup) for dup in duplicates]
    LogEntry.objects.log_actions(
        user_id=user.pk,
        queryset=duplicates,
        action_flag=DELETION,
        change_message=f"Deleted while merging into '{primary}'.",
    )

    # 5. Remove the duplicates; their remaining reverse links cascade away.
    for dup in duplicates:
        dup.delete()

    # 6. Record the merge on the surviving record's admin history.
    LogEntry.objects.log_actions(
        user_id=user.pk,
        queryset=[primary],
        action_flag=CHANGE,
        change_message="Merged duplicate client record(s): "
        + "; ".join(duplicate_reprs)
        + fields_note
        + links_note,
        single_object=True,
    )
    return primary


def _relink_to_primary(primary: Client, duplicates: Sequence[Client]) -> dict[str, int]:
    """Re-point every related object of ``duplicates`` at ``primary``.

    Returns the number of re-pointed relations per related model, keyed by
    the model's verbose plural name, e.g. ``{"task records": 2}``.
    """
    relinked: dict[str, int] = {}
    for rel in Client._meta.related_objects:
        if isinstance(rel, ManyToManyRel):
            moved = _move_m2m_links(primary, duplicates, rel)
            if moved:
                # str(): verbose_name_plural may be a lazy translation proxy.
                relinked[str(rel.related_model._meta.verbose_name_plural)] = moved
        elif isinstance(rel, OneToOneRel):
            raise TypeError(
                f"Cannot merge clients: {rel.related_model.__name__} has a "
                "one-to-one relation to Client."
            )
        elif isinstance(rel, ManyToOneRel):
            if rel.field.unique:
                raise ValueError(
                    f"Cannot merge clients: {rel.related_model.__name__}."
                    f"{rel.field.name} is a unique relation."
                )
            moved = 0
            for dup in duplicates:
                moved += rel.related_model._default_manager.filter(
                    **{rel.field.name: dup.pk}
                ).update(**{rel.field.name: primary.pk})
            if moved:
                # str(): verbose_name_plural may be a lazy translation proxy.
                relinked[str(rel.related_model._meta.verbose_name_plural)] = moved
    return relinked


def _move_m2m_links(
    primary: Client, duplicates: Sequence[Client], rel: ManyToManyRel
) -> int:
    """Re-point one M2M relation (e.g. TaskRecord.clients) at the primary.

    Returns the number of links moved.
    """
    accessor = rel.get_accessor_name()
    if not accessor:
        return 0
    # Re-link from the owning side (record.clients.add(primary)) rather than
    # the Client side: m2m_changed reports the instance whose manager was
    # used, so a client-side add would mis-attribute any auditlog entry to
    # the Client with the related model's field name.
    field_name = rel.field.name
    already_linked = set(getattr(primary, accessor).values_list("pk", flat=True))
    moved = 0
    for dup in duplicates:
        # The auto-created through table enforces uniqueness on
        # (record, client), so only re-link records the primary is missing.
        to_move = list(getattr(dup, accessor).exclude(pk__in=already_linked))
        for record in to_move:
            getattr(record, field_name).add(primary)
        moved += len(to_move)
        already_linked.update(rec.pk for rec in to_move)
    return moved


def _relinked_note(relinked: Mapping[str, int]) -> str:
    """Human-readable counts, e.g. "1 case note, 2 task records"."""
    labels = []
    for name, count in sorted(relinked.items()):
        label = name if count != 1 else name.removesuffix("s")
        labels.append(f"{count} {label}")
    return ", ".join(labels)


def merge_summary(merge: Mapping[str, Any]) -> str:
    """One-line summary of the merge context stored on auditlog entries.

    ``merge`` is ``LogEntry.additional_data["merge"]``, e.g.::

        {"surviving_record": "bcrf", "merged_records": ["jwhh"],
         "relinked_case_notes": 2}

    rendered as ``bcrf ← jwhh; relinked 2 case notes``. Used by the admin
    to flag merge entries in the audit log list and on client audit
    history pages.
    """
    merged = ", ".join(merge.get("merged_records", []))
    summary = f"{merge.get('surviving_record', '?')} ← {merged}"
    relinked = {
        key.removeprefix("relinked_").replace("_", " "): value
        for key, value in merge.items()
        if key.startswith("relinked_")
    }
    if relinked:
        summary += f"; relinked {_relinked_note(relinked)}"
    return summary

"""The task state machine — the same pattern as enquiries/state.py.

Deliberately a second small table rather than a shared generic engine: two
state machines with five and twelve states are clearer as two readable dicts
than as one abstraction that has to be parameterised to understand.
"""

from __future__ import annotations

from django.db import transaction
from rest_framework import status as http_status

from core.exceptions import DomainError
from fieldwork.models import SiteTask, TaskEvent, TaskStatus

T = TaskStatus

ALLOWED: dict[str, set[str]] = {
    T.ASSIGNED: {T.IN_PROGRESS},
    T.IN_PROGRESS: {T.SUBMITTED},
    T.SUBMITTED: {T.APPROVED, T.REJECTED},
    T.REJECTED: {T.SUBMITTED},  # correct and resubmit
    T.APPROVED: set(),  # terminal
}


class InvalidTaskTransition(DomainError):
    status_code = http_status.HTTP_409_CONFLICT
    code = "invalid_task_transition"
    default_detail = "That task status change is not allowed."


@transaction.atomic
def transition_task(task: SiteTask, *, to: str, actor, comment: str = "", **extra_fields):
    locked = SiteTask.objects.select_for_update().get(pk=task.pk)

    if to not in ALLOWED[locked.status]:
        allowed = ", ".join(sorted(ALLOWED[locked.status])) or "nothing (terminal state)"
        raise InvalidTaskTransition(
            f"Task #{locked.pk} is {locked.status} and cannot move to {to}. Allowed: {allowed}."
        )

    TaskEvent.objects.create(
        task=locked,
        from_status=locked.status,
        to_status=to,
        actor=actor,
        comment=comment,
    )

    locked.status = to
    for field, value in extra_fields.items():
        setattr(locked, field, value)
    locked.save(update_fields=["status", "updated_at", *extra_fields.keys()])

    task.status = locked.status
    for field, value in extra_fields.items():
        setattr(task, field, value)
    return locked

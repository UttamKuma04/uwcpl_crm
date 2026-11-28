"""The enquiry state machine.

The transition table below *is* the business process — the brief's "work moves
from department to department through triggers", written once and readable in
twenty lines.

Scattering `enquiry.status = X; enquiry.save()` across a dozen views guarantees
that one of them eventually forgets the audit row. So there is exactly one
function that may write `status`, and it cannot run without writing the event.
"""

from __future__ import annotations

from django.db import transaction
from rest_framework import status as http_status

from core.exceptions import DomainError
from enquiries.models import Enquiry, EnquiryEvent, EnquiryStatus

S = EnquiryStatus

ALLOWED: dict[str, set[str]] = {
    S.NEW: {S.CLASSIFIED},
    # A direct-quotation enquiry skips the site-visit branch entirely.
    S.CLASSIFIED: {S.ROUTED, S.QUOTED},
    S.ROUTED: {S.TL_ASSIGNED},
    S.TL_ASSIGNED: {S.VISIT_ASSIGNED},
    S.VISIT_ASSIGNED: {S.IN_PROGRESS},
    S.IN_PROGRESS: {S.SUBMITTED},
    S.SUBMITTED: {S.APPROVED, S.REJECTED},
    S.REJECTED: {S.SUBMITTED},  # correct and resubmit — the only loop
    S.APPROVED: {S.QUOTED},
    S.QUOTED: {S.QUOTED, S.WON, S.LOST},  # QUOTED -> QUOTED is a revision
    S.WON: set(),  # terminal
    S.LOST: set(),  # terminal
}


class InvalidTransition(DomainError):
    """Surfaced as 409 Conflict: the request was well formed, but the enquiry is
    not in a state where it makes sense."""

    status_code = http_status.HTTP_409_CONFLICT
    code = "invalid_transition"
    default_detail = "That status change is not allowed."


@transaction.atomic
def transition(enquiry: Enquiry, *, to: str, actor, comment: str = "", **extra_fields) -> Enquiry:
    """Move an enquiry to `to`, recording who did it and when.

    `select_for_update` means two team leaders cannot approve and reject the
    same report simultaneously: the second one waits, then fails the
    transition check against the status the first one committed.

    `extra_fields` are status-coupled columns (po_amount, lost_reason, ...)
    written in the same UPDATE as the status, so a CHECK constraint such as
    "WON requires a PO amount" can never see a half-applied row.
    """
    locked = Enquiry.objects.select_for_update().get(pk=enquiry.pk)

    if to not in ALLOWED[locked.status]:
        allowed = ", ".join(sorted(ALLOWED[locked.status])) or "nothing (terminal state)"
        raise InvalidTransition(
            f"{locked.code} is {locked.status} and cannot move to {to}. Allowed: {allowed}."
        )

    # The event row is written before the status changes, so a crash can leave
    # an event without a status change, never a status change without an event.
    EnquiryEvent.objects.create(
        enquiry=locked,
        from_status=locked.status,
        to_status=to,
        actor=actor,
        comment=comment,
    )

    locked.status = to
    for field, value in extra_fields.items():
        setattr(locked, field, value)
    locked.save(update_fields=["status", "updated_at", *extra_fields.keys()])

    # Keep the caller's in-memory instance consistent with what was committed.
    enquiry.status = locked.status
    for field, value in extra_fields.items():
        setattr(enquiry, field, value)
    return locked

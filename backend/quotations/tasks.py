"""Quotation PDF rendering.

Off the request path on purpose: WeasyPrint takes a second or two, and a
synchronous render turns a 150 ms endpoint into a 3-second one while holding a
worker that could have served twenty other requests.

The quotation already holds every value the document needs as a snapshot, so
the task reads one row plus its lines and never consults the Price Master.
"""

from __future__ import annotations

import logging

from celery import shared_task
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


@shared_task(name="quotations.render_quotation_pdf", queue="reports")
def render_quotation_pdf(quotation_id: int) -> str:
    from quotations.models import Quotation

    quotation = (
        Quotation.objects.select_related("enquiry", "enquiry__customer", "created_by")
        .prefetch_related("items")
        .filter(pk=quotation_id)
        .first()
    )
    if quotation is None:
        return ""

    html = render_to_string(
        "quotations/quotation.html",
        {"quotation": quotation, "items": quotation.items.all(), "enquiry": quotation.enquiry},
    )

    try:
        from weasyprint import HTML
    except (ImportError, OSError) as exc:  # pragma: no cover
        # WeasyPrint needs native libraries. Failing loudly in the log beats a
        # 500 on an endpoint that is a bonus feature.
        logger.error("WeasyPrint unavailable: %s", exc)
        return ""

    pdf_bytes = HTML(string=html).write_pdf()
    key = f"quotations/{quotation.enquiry.code}-V{quotation.version}.pdf"
    if default_storage.exists(key):
        default_storage.delete(key)
    default_storage.save(key, ContentFile(pdf_bytes))

    Quotation.objects.filter(pk=quotation.pk).update(pdf_key=key)
    logger.info("Rendered %s", key)
    return key

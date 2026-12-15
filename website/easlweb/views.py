"""Non-API Django views.

Everything the Vue SPA renders has moved to the Ninja API (see
``easlweb.api``); only these server-side concerns remain here:

- ``attachment_download`` — authenticated download of case note attachments
- ``serve_web_app`` — serves the built SPA (index page + root catch-all)
"""

from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponse

from easlweb.models import CaseNoteAttachment


@login_required
def attachment_download(request, pk):
    """Serve an attached file, enforcing basic access control."""
    attachment = CaseNoteAttachment.objects.select_related("case_note__author").get(
        pk=pk
    )
    note = attachment.case_note
    # Restrict to the note's author, or management/staff (external
    # clinicians are read-only).
    if request.user != note.author and not request.user.has_staff_access:
        raise PermissionDenied("You do not have permission to download this file.")
    response = FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_filename,
    )
    # Content-Type is guessed by FileResponse from filename, but we can override
    if attachment.mime_type:
        response["Content-Type"] = attachment.mime_type
    return response


# --- SPA catch-all ---

WEB_APP_INDEX = (
    Path(__file__).resolve().parent.parent.parent / "spa" / "dist" / "index.html"
)


@login_required
def serve_web_app(request, path=""):
    """Serve the web SPA index.html — the site's index page and catch-all.

    Mounted for "" and every path not matched by a Django URL (see urls.py).
    Vue Router resolves the client-side route; we just return the same HTML.

    no-cache (revalidate each time, not never-cache) so a full page load
    always picks up the latest build's HTML; the hashed assets it references
    stay immutable.  Part of the SPA upgrade trigger (issue #15): a stale
    tab's reload must not serve a browser-cached old shell.
    """
    response = HttpResponse(WEB_APP_INDEX.read_text(), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response

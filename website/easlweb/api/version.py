"""Deployment build id endpoint (SPA upgrade trigger, issue #15).

deploy.sh writes the deployed commit id to ``.build-id`` (see
easlweb.middleware.get_build_id).  The SPA compares it against the id baked
into its own bundle (``VITE_BUILD_ID``) and prompts the user to refresh when
they differ, so an upgraded backend never has to talk to an outdated client.

Unauthenticated by design: the endpoint only reveals a commit id, and an
idle stale tab must be able to poll it regardless of session state.
"""

from ninja import Router, Schema

from easlweb.middleware import get_build_id

router = Router()

# Keep in sync with the version declared in easlweb/api/__init__.py.
API_VERSION = "1.0.0"


class VersionOut(Schema):
    build_id: str
    api_version: str


@router.get("", response=VersionOut, auth=None)
def version(request):
    return {"build_id": get_build_id(), "api_version": API_VERSION}

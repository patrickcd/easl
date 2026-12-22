"""Django Ninja API for the EASL field app."""

from ninja import NinjaAPI

from .activities import router as activities_router
from .auth import EasyAuth
from .clients import router as clients_router
from .contracts import router as contracts_router
from .dashboard import router as dashboard_router
from .me import router as me_router
from .memos import router as memos_router
from .notes import router as notes_router
from .projects import router as projects_router
from .tasks import router as tasks_router
from .version import router as version_router

api = NinjaAPI(
    title="EASL Field API",
    version="1.0.0",
    auth=EasyAuth(),
    docs_url="/docs/",
    openapi_url="/openapi.json",
)

api.add_router("/me/", me_router)
api.add_router("/projects/", projects_router)
api.add_router("/contracts/", contracts_router)
api.add_router("/clients/", clients_router)
api.add_router("/task-records/", tasks_router)
api.add_router("/case-notes/", notes_router)
api.add_router("/memos/", memos_router)
api.add_router("/activities/", activities_router)
api.add_router("/dashboard/", dashboard_router)
api.add_router("/version/", version_router)

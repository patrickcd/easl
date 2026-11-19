"""Current user endpoint."""

from ninja import Router

from .schemas import UserOut

router = Router()


@router.get("", response=UserOut)
def me(request):
    user = request.auth
    return {
        "id": user.id,
        "username": user.username,
        "email_address": user.email_address,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": user.get_full_name() or user.username,
        "user_type": user.user_type,
        "profession": user.profession,
        "hours_per_week": user.hours_per_week,
        "assigned_projects": [
            {"id": p.id, "name": p.name}
            for p in user.assigned_projects.all()
        ],
    }

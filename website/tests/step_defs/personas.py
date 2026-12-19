"""Persona mapping for the BDD contract suite.

Scenarios speak product language ("an EASL staff member"); this module is
the single place where a persona maps onto a concrete role.  Permission
semantics start here — audit changes to who-can-do-what in this file.
"""

from easlweb.models import User

PERSONAS = {
    "EASL staff member": User.UserType.STAFF,
    "manager": User.UserType.MANAGEMENT,
    "external clinician": User.UserType.EXTERNAL,
}


def create_persona_user(name: str, persona: str = "EASL staff member") -> User:
    """Create (or fetch) the named user with the persona's role."""
    username = name.lower().replace(" ", "-")
    parts = name.split()
    user, _ = User.objects.get_or_create(
        username=username,
        defaults={
            "first_name": parts[0] if parts else name,
            "last_name": " ".join(parts[1:]),
            "email_address": f"{username}@example.com",
            "user_type": PERSONAS[persona],
        },
    )
    return user

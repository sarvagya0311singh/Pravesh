"""Identity module: users, sessions, roles and Google sign-in (Milestone 2).

Other modules use only the public dependencies exported here; they never import this
module's models or query its tables directly (D-003).

    from app.modules.identity import CurrentUser, OptionalUser, Role, User, require_role

`User` is exported for type annotations only (read its attributes; don't query its table).
"""

from app.modules.identity.contacts import (
    Contact,
    contact_for,
    emails_for,
    names_for,
    user_ids_matching,
)
from app.modules.identity.dependencies import (
    CurrentUser,
    OptionalUser,
    current_user,
    optional_user,
    require_role,
)
from app.modules.identity.models import Role, User

__all__ = [
    "Contact",
    "CurrentUser",
    "OptionalUser",
    "Role",
    "User",
    "contact_for",
    "current_user",
    "emails_for",
    "names_for",
    "optional_user",
    "require_role",
    "user_ids_matching",
]

"""Identity module: users, sessions, roles and Google sign-in (Milestone 2).

Other modules use only the public dependencies exported here; they never import this
module's models or query its tables directly (D-003).

    from app.modules.identity import CurrentUser, require_role
"""

from app.modules.identity.dependencies import CurrentUser, current_user, require_role
from app.modules.identity.models import Role

__all__ = ["CurrentUser", "Role", "current_user", "require_role"]

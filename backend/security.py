"""Password hashing (bcrypt) and service-layer RBAC guards."""

import bcrypt

from backend.models import CurrentUser, Role


class AuthenticationError(ValueError):
    """Raised when login credentials are invalid or the account is inactive."""


class AuthorizationError(PermissionError):
    """Raised when a user attempts an action outside their role permissions."""


def hash_password(plain_password: str) -> str:
    if len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))


def require_role(user: CurrentUser | None, *allowed_roles: Role | str) -> CurrentUser:
    """Validate that `user` is logged in, active, and holds one of `allowed_roles`."""
    if user is None:
        raise AuthorizationError("Authentication is required.")
    if not user.is_active:
        raise AuthorizationError("Account is deactivated.")

    allowed = {Role(r) for r in allowed_roles}
    if allowed and user.role not in allowed:
        allowed_names = ", ".join(r.value for r in allowed)
        raise AuthorizationError(
            f"Role '{user.role.value}' cannot perform this action (requires: {allowed_names})."
        )
    return user

from app.errors import Error


def require_permission(user, permission):
    if user["password_change_required"]:
        raise Error(403, "PASSWORD_CHANGE_REQUIRED", "Change your password before continuing.")
    if permission not in user["permissions"]:
        raise Error(403, "PERMISSION_DENIED", "You do not have permission for this operation.")

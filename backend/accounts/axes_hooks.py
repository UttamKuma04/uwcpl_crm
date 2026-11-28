"""Tell django-axes where the username lives on a DRF JSON login request.

Axes looks for a form field called `username` in request.POST. Our login is a
JSON POST whose login field is `email`, so without this hook every failed
attempt would be recorded against an empty username and the lockout would
never bind to the right account.
"""


def get_client_username(request, credentials=None) -> str:
    if credentials:
        for key in ("email", "username"):
            value = credentials.get(key)
            if value:
                return value
    data = getattr(request, "data", None)
    if not isinstance(data, dict):
        data = getattr(request, "POST", {}) or {}
    return data.get("email") or data.get("username") or ""

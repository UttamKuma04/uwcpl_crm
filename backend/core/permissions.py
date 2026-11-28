"""Authorisation, decided in one file.

The answer to "where is authorisation decided?" is this module: a dict of
action -> allowed roles, read by one permission class. Adding a capability is
one line here, and `GET /api/v1/me/` serves the same dict to the frontend so
the menu cannot drift from the rules.

This is only half the story. Role checks stop a Technician from calling the
approve endpoint; they do not stop Technician A from reading Technician B's
task by guessing an id. That is queryset scoping — see core/mixins.py.
"""

from rest_framework.permissions import BasePermission

from accounts.models import Role

# --------------------------------------------------------------------------
# action -> roles allowed to perform it
# --------------------------------------------------------------------------
PERMISSIONS: dict[str, set[str]] = {
    # Enquiries
    "enquiry.view": {
        Role.SALES,
        Role.TEAM_LEADER,
        Role.DESIGN_MANAGER,
        Role.ACCOUNTS,
        Role.ADMIN,
        Role.TECHNICIAN,
    },
    "enquiry.create": {Role.SALES, Role.ADMIN},
    "enquiry.classify": {Role.SALES, Role.ADMIN},
    "enquiry.assign_tl": {Role.DESIGN_MANAGER, Role.ADMIN},
    "enquiry.close": {Role.SALES, Role.ADMIN},
    # Customers
    "customer.view": {
        Role.SALES,
        Role.TEAM_LEADER,
        Role.DESIGN_MANAGER,
        Role.ACCOUNTS,
        Role.ADMIN,
    },
    "customer.create": {Role.SALES, Role.ADMIN},
    # Users: only the roles that make assignments need the dropdown.
    "user.list_assignable": {Role.TEAM_LEADER, Role.DESIGN_MANAGER, Role.ADMIN},
    # Field work
    "task.view": {Role.TEAM_LEADER, Role.TECHNICIAN, Role.ADMIN},
    "task.assign": {Role.TEAM_LEADER, Role.ADMIN},
    "task.progress": {Role.TECHNICIAN, Role.ADMIN},
    "report.view": {Role.TEAM_LEADER, Role.TECHNICIAN, Role.ADMIN},
    "report.create": {Role.TECHNICIAN, Role.ADMIN},
    "report.review": {Role.TEAM_LEADER, Role.ADMIN},
    # Quotations and prices
    "quotation.view": {
        Role.SALES,
        Role.TEAM_LEADER,
        Role.DESIGN_MANAGER,
        Role.ACCOUNTS,
        Role.ADMIN,
    },
    "quotation.create": {Role.SALES, Role.ADMIN},
    "price.read": {
        Role.SALES,
        Role.TEAM_LEADER,
        Role.DESIGN_MANAGER,
        Role.ACCOUNTS,
        Role.ADMIN,
        Role.TECHNICIAN,
    },
    "price.write": {Role.ADMIN},  # and only through the Django admin
    # Follow-ups
    "followup.view": {Role.SALES, Role.ADMIN},
    "followup.log": {Role.SALES, Role.ADMIN},
    # Dashboard
    "dashboard.view": {
        Role.SALES,
        Role.TEAM_LEADER,
        Role.DESIGN_MANAGER,
        Role.ACCOUNTS,
        Role.ADMIN,
    },
}

# --------------------------------------------------------------------------
# Menus. The frontend renders from this, served by /me/, rather than from a
# role -> menu map duplicated in TypeScript that would silently drift.
# --------------------------------------------------------------------------
ROLE_MENUS: dict[str, list[str]] = {
    Role.SALES: ["dashboard", "enquiries", "quotations", "followups", "price-master"],
    Role.TEAM_LEADER: ["dashboard", "enquiries", "tasks", "price-master"],
    Role.DESIGN_MANAGER: ["dashboard", "enquiries", "price-master"],
    Role.ACCOUNTS: ["dashboard", "enquiries", "quotations", "price-master"],
    Role.ADMIN: [
        "dashboard",
        "enquiries",
        "tasks",
        "quotations",
        "followups",
        "price-master",
        "admin",
    ],
    Role.TECHNICIAN: ["tasks"],
}


def actions_for(role: str) -> list[str]:
    """Every action the role may perform, sorted for a stable API response."""
    return sorted(action for action, roles in PERMISSIONS.items() if role in roles)


def menus_for(role: str) -> list[str]:
    return ROLE_MENUS.get(role, [])


class HasAction(BasePermission):
    """Gate a view on a named action.

    Set `required_action = "enquiry.create"` on the view, or
    `required_action_map = {"list": "enquiry.view", "create": "enquiry.create"}`
    on a ViewSet whose methods need different actions.

    A view with neither declares no special requirement and falls back to
    "must be authenticated".
    """

    message = "Your role does not permit this action."

    @staticmethod
    def _required_action(request, view) -> str | None:
        action_map = getattr(view, "required_action_map", None)
        if action_map:
            # ViewSet action ("list", "create", ...) first, then HTTP method.
            key = getattr(view, "action", None)
            if key in action_map:
                return action_map[key]
            if request.method.lower() in action_map:
                return action_map[request.method.lower()]
        return getattr(view, "required_action", None)

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        action = self._required_action(request, view)
        if action is None:
            return True
        # .get(action, set()) — an unknown action denies rather than allows.
        return user.role in PERMISSIONS.get(action, set())

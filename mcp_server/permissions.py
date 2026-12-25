"""Who may do what. This table is the only place roles are given abilities; the API enforces it on every
request and the web app only uses it to decide which buttons to show."""

PERMISSIONS: dict[str, set[str]] = {
    "check:run": {"admin", "safety_lead", "ad", "director"},
    "check:override": {"admin", "safety_lead"},
    "scene:write": {"admin", "safety_lead", "ad"},
    "production:create": {"admin", "ad", "director"},
    "production:manage": {"admin"},  # the owner of a production may manage it too
    "script:import": {"admin", "ad", "director"},
    "media:generate": {"admin", "ad", "director", "sound"},
    "media:approve": {"admin", "director", "sound"},
    "dailies:upload": {"admin", "ad", "director", "sound"},
    "rehearsal:view_all": {"admin", "director"},
    "rule:write": {"admin"},
    "user:manage": {"admin"},
    "system:view": {"admin"},
}


def can(role: str, permission: str) -> bool:
    return role in PERMISSIONS[permission]


def permissions_for(role: str) -> list[str]:
    return sorted(name for name, roles in PERMISSIONS.items() if role in roles)

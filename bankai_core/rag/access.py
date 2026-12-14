"""ONE place that maps a document's access level to the roles allowed to
read it. Change policy here, nowhere else."""
from bankai_core.models import Role

ACCESS_LEVELS: dict[str, frozenset[str]] = {
    "public": frozenset({Role.customer.value, Role.employee.value,
                         Role.analyst.value, Role.admin.value}),
    "internal": frozenset({Role.employee.value, Role.admin.value}),
}


def roles_for(level: str) -> frozenset[str]:
    try:
        return ACCESS_LEVELS[level]
    except KeyError:
        # Fail CLOSED: a typo like "intrnal" must stop the app from loading,
        # not silently publish the document.
        raise ValueError(f"Unknown access level: {level!r}") from None

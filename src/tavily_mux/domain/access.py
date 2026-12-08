from dataclasses import dataclass

from tavily_mux.domain.enums import ScopeType

DEFAULT_GROUP_ID = "default"


@dataclass(frozen=True, slots=True)
class AccessContext:
    id: str
    name: str
    scope: ScopeType
    group_id: str | None
    session_version: int

    @property
    def is_admin(self) -> bool:
        return self.scope is ScopeType.ADMIN

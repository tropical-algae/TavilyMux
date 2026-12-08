import hmac
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request, Security, status
from fastapi.security import SecurityScopes
from sqlalchemy.orm import Session

from tavily_mux.domain.access import AccessContext
from tavily_mux.domain.enums import ScopeType
from tavily_mux.persistence.models import AdminCredential, User
from tavily_mux.services.access import require_pool_access
from tavily_mux.services.authentication import admin_context, user_context
from tavily_mux.services.bootstrap import ApplicationContext

SESSION_COOKIE = "tavily_mux_session"
CSRF_COOKIE = "tavily_mux_csrf"


def get_context(request: Request) -> ApplicationContext:
    context: ApplicationContext | None = request.app.state.context
    if context is None or not context.ready:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Service is starting")
    return context


async def get_session(request: Request) -> AsyncIterator[Session]:
    context = get_context(request)
    with context.database.session() as session:
        yield session


async def get_current_actor(
    request: Request,
    security_scopes: SecurityScopes,
    session: Annotated[Session, Depends(get_session)],
    tavily_mux_session: str | None = Cookie(default=None),
) -> AccessContext:
    if not tavily_mux_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    context = get_context(request)
    payload = context.secrets.verify_session(tavily_mux_session)
    if payload is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    if payload.get("kind") == "admin" and payload.get("sub") == "1":
        admin = session.get(AdminCredential, 1)
        actor = admin_context(admin) if admin else None
    elif payload.get("kind") == "user" and isinstance(payload.get("sub"), str):
        user = session.get(User, payload["sub"])
        actor = user_context(user) if user and user.enabled else None
    else:
        actor = None
    if actor is None or payload.get("version") != actor.session_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session has been revoked")
    if security_scopes.scopes and actor.scope not in security_scopes.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
    return actor


async def require_csrf(
    csrf_header: str | None = Header(default=None, alias="X-CSRF-Token"),
    csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE),
) -> None:
    if not csrf_header or not csrf_cookie or not hmac.compare_digest(csrf_header, csrf_cookie):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid CSRF token")


SessionDep = Annotated[Session, Depends(get_session)]
AdminDep = Annotated[AccessContext, Security(get_current_actor, scopes=[ScopeType.ADMIN])]
EditorDep = Annotated[
    AccessContext, Security(get_current_actor, scopes=[ScopeType.ADMIN, ScopeType.USER])
]
ViewerDep = Annotated[AccessContext, Security(get_current_actor, scopes=list(ScopeType))]
CsrfDep = Annotated[None, Depends(require_csrf)]


async def accessible_pool(pool_id: str, session: SessionDep, actor: ViewerDep) -> None:
    require_pool_access(session, actor, pool_id)

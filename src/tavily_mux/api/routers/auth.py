from fastapi import APIRouter, Request, Response, status

from tavily_mux.api.dependencies import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    CsrfDep,
    SessionDep,
    ViewerDep,
    get_context,
)
from tavily_mux.api.schemas.auth import (
    AuthStatus,
    ChangeSecretRequest,
    LoginRequest,
    LoginResponse,
)
from tavily_mux.services import authentication
from tavily_mux.services.bootstrap import ApplicationContext

router = APIRouter()


def _set_auth_cookies(
    response: Response,
    context: ApplicationContext,
    *,
    session_token: str,
    csrf_token: str,
    remember: bool,
) -> None:
    settings = context.settings
    max_age = settings.SESSION_MAX_AGE_SECONDS if remember else None
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=max_age,
        secure=settings.COOKIE_SECURE,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=max_age,
        secure=settings.COOKIE_SECURE,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> LoginResponse:
    context = get_context(request)
    actor = authentication.authenticate(session, context.secrets, payload.secret)
    csrf_token = authentication.generate_csrf_token()
    session_token = context.secrets.create_session(
        actor.session_version,
        context.settings.SESSION_MAX_AGE_SECONDS,
        subject=actor.id,
        kind="admin" if actor.is_admin else "user",
    )
    _set_auth_cookies(
        response,
        context,
        session_token=session_token,
        csrf_token=csrf_token,
        remember=payload.remember,
    )
    return LoginResponse(csrf_token=csrf_token)


@router.get("/me", response_model=AuthStatus)
async def auth_status(actor: ViewerDep) -> AuthStatus:
    return AuthStatus(actor=actor)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, _: ViewerDep, __: CsrfDep) -> Response:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.put("/secret", status_code=status.HTTP_204_NO_CONTENT)
async def change_admin_secret(
    payload: ChangeSecretRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    actor: ViewerDep,
    __: CsrfDep,
) -> Response:
    authentication.change_secret(
        session,
        get_context(request).secrets,
        actor,
        current_secret=payload.current_secret,
        new_secret=payload.new_secret,
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response

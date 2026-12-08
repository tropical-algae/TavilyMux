from pydantic import BaseModel, Field

from tavily_mux.domain.access import AccessContext


class LoginRequest(BaseModel):
    secret: str = Field(min_length=1, max_length=500)
    remember: bool = False


class LoginResponse(BaseModel):
    authenticated: bool = True
    csrf_token: str


class ChangeSecretRequest(BaseModel):
    current_secret: str = Field(min_length=1, max_length=500)
    new_secret: str = Field(min_length=12, max_length=500)


class AuthStatus(BaseModel):
    authenticated: bool = True
    actor: AccessContext

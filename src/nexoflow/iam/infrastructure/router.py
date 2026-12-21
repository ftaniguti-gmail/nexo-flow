"""FastAPI router and dependencies for the IAM bounded context."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from nexoflow.config import get_settings
from nexoflow.iam.application.services import AuthService
from nexoflow.iam.domain.exceptions import (
    EmailAlreadyRegisteredError,
    InsufficientPermissionsError,
    InvalidCredentialsError,
    InvalidTokenError,
    WeakPasswordError,
)
from nexoflow.iam.domain.models import (
    ApiKey,
    AuthContext,
    Membership,
    Organization,
    Role,
    User,
)
from nexoflow.iam.domain.security import TokenPayload, create_access_token
from nexoflow.iam.infrastructure.repositories import (
    SqlAlchemyApiKeyRepository,
    SqlAlchemyOrganizationRepository,
    SqlAlchemyUserRepository,
    get_session_factory,
)

BEARER_PREFIX: Final[str] = "Bearer "
TOKEN_TYPE_BEARER: Final[Literal["bearer"]] = "bearer"

router = APIRouter(prefix="/api/v1/iam", tags=["iam"])


class RegisterRequest(BaseModel):
    """Registration payload accepted by the public API."""

    email: EmailStr
    password: str
    full_name: str
    organization_name: str | None = None


class LoginRequest(BaseModel):
    """Login payload accepted by the public API."""

    email: EmailStr
    password: str


class UserPublicResponse(BaseModel):
    """Public user representation without credential fields."""

    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime


class OrganizationResponse(BaseModel):
    """Public organization representation."""

    id: UUID
    name: str
    slug: str
    created_at: datetime


class RegisterResponse(BaseModel):
    """Registration response containing the user, organization, and JWT."""

    user: UserPublicResponse
    organization: OrganizationResponse
    access_token: str
    token_type: Literal["bearer"] = TOKEN_TYPE_BEARER


class LoginResponse(BaseModel):
    """Login response containing a bearer access token."""

    access_token: str
    token_type: Literal["bearer"] = TOKEN_TYPE_BEARER


class MeResponse(BaseModel):
    """Resolved authentication context for the current request."""

    user_id: UUID | None
    organization_id: UUID
    role: Role
    auth_method: Literal["jwt", "api_key"]


class ApiKeyCreateRequest(BaseModel):
    """API key creation payload."""

    name: str


class ApiKeyCreateResponse(BaseModel):
    """API key creation response exposing the plaintext key once."""

    id: UUID
    name: str
    key_prefix: str
    plain_key: str


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield a transactional request-scoped database session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthService:
    """Build an AuthService backed by SQLAlchemy repositories."""
    return AuthService(
        user_repository=SqlAlchemyUserRepository(session),
        organization_repository=SqlAlchemyOrganizationRepository(session),
        api_key_repository=SqlAlchemyApiKeyRepository(session),
        jwt_secret_key=get_settings().JWT_SECRET_KEY,
    )


async def get_current_context(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> AuthContext:
    """Resolve the authenticated request context from JWT or API key headers."""
    try:
        jwt_token = _extract_bearer_token(authorization)
        return await auth_service.verify_access(jwt_token=jwt_token, api_key=x_api_key)
    except (InvalidCredentialsError, InvalidTokenError) as error:
        raise _build_http_error(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid authentication credentials",
        ) from error


AuthServiceDependency = Annotated[AuthService, Depends(get_auth_service)]
CurrentContextDependency = Annotated[
    AuthContext,
    Depends(get_current_context),
]


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    response_model=RegisterResponse,
)
async def register_account(
    request: RegisterRequest,
    auth_service: AuthServiceDependency,
) -> RegisterResponse:
    """Register a user, create a workspace, and return a bearer token."""
    user, organization, membership = await _register_or_raise(auth_service, request)
    return _build_register_response(user, organization, membership)


@router.post("/auth/login", response_model=LoginResponse)
async def login_user(
    request: LoginRequest,
    auth_service: AuthServiceDependency,
) -> LoginResponse:
    """Authenticate a user and return a bearer token."""
    user, membership = await _authenticate_or_raise(auth_service, request)
    access_token = _issue_access_token(
        user.id,
        membership.organization_id,
        membership.role,
    )
    return LoginResponse(access_token=access_token)


@router.get("/me", response_model=MeResponse)
async def read_current_identity(
    context: CurrentContextDependency,
) -> MeResponse:
    """Return the authentication context resolved for the request."""
    return MeResponse(
        user_id=context.user_id,
        organization_id=context.organization_id,
        role=context.role,
        auth_method=context.auth_method,
    )


@router.post(
    "/api-keys",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiKeyCreateResponse,
)
async def create_organization_api_key(
    request: ApiKeyCreateRequest,
    context: CurrentContextDependency,
    auth_service: AuthServiceDependency,
) -> ApiKeyCreateResponse:
    """Create an organization-scoped API key for an OWNER."""
    api_key, plain_key = await _create_api_key_or_raise(
        auth_service,
        context,
        request,
    )
    return _build_api_key_response(api_key, plain_key)


def _extract_bearer_token(authorization: str | None) -> str | None:
    if authorization is None:
        return None
    if not authorization.startswith(BEARER_PREFIX):
        raise InvalidCredentialsError("Unsupported authorization scheme")
    token = authorization.removeprefix(BEARER_PREFIX).strip()
    if not token:
        raise InvalidCredentialsError("Empty bearer token")
    return token


def _issue_access_token(user_id: UUID, organization_id: UUID, role: Role) -> str:
    payload = TokenPayload(
        user_id=user_id,
        organization_id=organization_id,
        role=role,
    )
    return create_access_token(payload, secret_key=get_settings().JWT_SECRET_KEY)


def _build_http_error(status_code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=detail)


async def _call_register(
    auth_service: AuthService,
    request: RegisterRequest,
) -> tuple[User, Organization, Membership]:
    return await auth_service.register_user(
        email=str(request.email),
        password=request.password,
        full_name=request.full_name,
        organization_name=request.organization_name,
    )


async def _register_or_raise(
    auth_service: AuthService,
    request: RegisterRequest,
) -> tuple[User, Organization, Membership]:
    try:
        return await _call_register(auth_service, request)
    except EmailAlreadyRegisteredError as error:
        raise _build_http_error(
            status.HTTP_409_CONFLICT,
            "Email already registered",
        ) from error
    except WeakPasswordError as error:
        raise _build_http_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            str(error),
        ) from error


async def _authenticate_or_raise(
    auth_service: AuthService,
    request: LoginRequest,
) -> tuple[User, Membership]:
    try:
        return await auth_service.authenticate_user(
            email=str(request.email),
            password=request.password,
        )
    except InvalidCredentialsError as error:
        raise _build_http_error(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid email or password",
        ) from error


async def _create_api_key_or_raise(
    auth_service: AuthService,
    context: AuthContext,
    request: ApiKeyCreateRequest,
) -> tuple[ApiKey, str]:
    try:
        return await auth_service.create_api_key(context, request.name)
    except InsufficientPermissionsError as error:
        raise _build_http_error(
            status.HTTP_403_FORBIDDEN,
            "Owner role required",
        ) from error


def _build_register_response(
    user: User,
    organization: Organization,
    membership: Membership,
) -> RegisterResponse:
    access_token = _issue_access_token(
        user.id,
        organization.id,
        membership.role,
    )
    return RegisterResponse(
        user=UserPublicResponse.model_validate(user, from_attributes=True),
        organization=OrganizationResponse.model_validate(
            organization,
            from_attributes=True,
        ),
        access_token=access_token,
    )


def _build_api_key_response(api_key: ApiKey, plain_key: str) -> ApiKeyCreateResponse:
    return ApiKeyCreateResponse(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        plain_key=plain_key,
    )

"""Registration, login, logout and the signed-in user's own profile."""
from fastapi import APIRouter, Response

from app.api.deps import Auth, SignedIn, Users
from app.api.errors import AppError, responses
from app.api.security import TOKEN_MINUTES, create_access_token
from app.api.v2.schemas import LoginIn, PasswordChange, ProfileUpdate, RegisterIn, TokenOut, UserOut
from app.config import get_settings

router = APIRouter(prefix="/auth", tags=["v2: auth and profile"])


def token_for(account: dict) -> TokenOut:
    return TokenOut(access_token=create_access_token(account), expires_in=TOKEN_MINUTES * 60,
                    user=UserOut.model_validate(account))


@router.post("/register", response_model=TokenOut, status_code=201, responses=responses(403, 409))
def register(body: RegisterIn, auth: Auth) -> TokenOut:
    """Create a requester account (role user) and sign in."""
    if not get_settings()["allow_registration"]:
        raise AppError(403, "Self-registration is turned off; ask an admin for an account")
    return token_for(auth.register(**body.model_dump()))


@router.post("/login", response_model=TokenOut, responses=responses(401, 403, 429))
def login(body: LoginIn, auth: Auth) -> TokenOut:
    """Sign in with a username and password (JSON); get a bearer token that lasts TOKEN_MINUTES."""
    return token_for(auth.login(body.username, body.password))


@router.post("/logout", status_code=204, responses=responses(401))
def logout(user: SignedIn, auth: Auth) -> Response:
    """Sign out: every token issued to this account so far stops working."""
    auth.logout(user["user_id"])
    return Response(status_code=204)


@router.get("/me", response_model=UserOut, responses=responses(401))
def me(user: SignedIn, users: Users) -> dict:
    return users.get(user["user_id"])


@router.patch("/me", response_model=UserOut, responses=responses(401, 409))
def update_me(body: ProfileUpdate, user: SignedIn, users: Users) -> dict:
    """Change your own name or email address."""
    return users.update_profile(user["user_id"], body.changes())


@router.post("/me/password", response_model=TokenOut, responses=responses(400, 401, 429))
def change_password(body: PasswordChange, user: SignedIn, auth: Auth) -> TokenOut:
    """Change your password. Other sessions are signed out; this answer carries a fresh token."""
    return token_for(auth.change_password(user["user_id"], body.current_password, body.new_password))

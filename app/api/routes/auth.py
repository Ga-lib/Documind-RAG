"""Account sign-up, sign-in and sign-out."""
from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user, get_token
from app.models.schemas import Credentials, SessionResponse, UserInfo
from app.services import account_service

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/signup", response_model=SessionResponse, status_code=201)
def sign_up(credentials: Credentials):
    return account_service.sign_up(credentials.email, credentials.password)


@router.post("/login", response_model=SessionResponse)
def sign_in(credentials: Credentials):
    return account_service.sign_in(credentials.email, credentials.password)


@router.post("/logout", status_code=204)
def sign_out(token: str = Depends(get_token)):
    account_service.sign_out(token)


@router.get("/me", response_model=UserInfo)
def me(user: dict = Depends(get_current_user)):
    return UserInfo(id=str(user["id"]), email=user["email"])

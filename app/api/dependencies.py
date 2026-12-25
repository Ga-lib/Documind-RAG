"""Request-scoped dependencies. Every service is bound to the signed-in user."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services import account_service
from app.services.user_document_service import UserDocumentService
from app.services.user_qa_service import UserQAService

_bearer = HTTPBearer(auto_error=False)


def get_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if not credentials:
        raise HTTPException(401, "Sign in to continue.")
    return credentials.credentials


def get_current_user(token: str = Depends(get_token)) -> dict:
    user = account_service.user_for_token(token)
    if not user:
        raise HTTPException(401, "Session expired. Please sign in again.")
    return user


def get_document_service(user: dict = Depends(get_current_user)) -> UserDocumentService:
    return UserDocumentService(user["id"])


def get_qa_service(user: dict = Depends(get_current_user)) -> UserQAService:
    return UserQAService(user["id"])

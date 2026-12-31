"""
Authentication API endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import AuthenticatedUser, create_token, get_current_user
from app.services.user_store import user_store

router = APIRouter()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    token: str
    username: str


class MeResponse(BaseModel):
    id: str
    username: str


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest):
    user = user_store.authenticate(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    return LoginResponse(token=create_token(user), username=user.username)


@router.get("/me", response_model=MeResponse)
async def me(user: AuthenticatedUser = Depends(get_current_user)):
    return MeResponse(id=user.id, username=user.username)

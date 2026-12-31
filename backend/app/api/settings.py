"""
Settings API endpoints
"""

from fastapi import APIRouter, Depends, HTTPException
import logging

from app.auth import AuthenticatedUser, get_current_user
from app.models.schemas import EtoroCredentialsCreate, EtoroCredentialsResponse
from app.services.credentials_store import CredentialsStore, validate_broker_base_url

logger = logging.getLogger(__name__)
router = APIRouter()
credentials_store = CredentialsStore()


@router.get("/etoro-credentials", response_model=EtoroCredentialsResponse)
async def get_etoro_credentials_status(user: AuthenticatedUser = Depends(get_current_user)):
    """Return masked status of configured eToro credentials."""
    try:
        return credentials_store.get_etoro_credentials_status(user.id)
    except Exception as e:
        logger.error(f"Error reading eToro credentials status: {e}")
        raise HTTPException(status_code=500, detail="Failed to read credentials status")


@router.post("/etoro-credentials", response_model=EtoroCredentialsResponse)
async def save_etoro_credentials(
    payload: EtoroCredentialsCreate,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Save eToro credentials in encrypted storage for the signed-in user."""
    try:
        validate_broker_base_url(payload.base_url)
        return credentials_store.save_etoro_credentials(
            user_id=user.id,
            api_key=payload.api_key,
            api_secret=payload.api_secret,
            base_url=payload.base_url,
            environment=payload.environment,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error saving eToro credentials: {e}")
        raise HTTPException(status_code=500, detail="Failed to save credentials")

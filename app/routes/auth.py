from fastapi import APIRouter, Request, HTTPException, Depends, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import User
from app.config import settings
import httpx
import logging
from urllib.parse import urlencode

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth")


@router.get("/salesforce")
async def init_salesforce_auth():
    """Initiate Salesforce OAuth 2.0 flow"""
    params = {
        "response_type": "code",
        "client_id": settings.SF_CLIENT_ID,
        "redirect_uri": settings.SF_CALLBACK_URL,
        "scope": "api refresh_token",
    }
    
    auth_url = f"https://login.salesforce.com/services/oauth2/authorize?{urlencode(params)}"
    
    return {"auth_url": auth_url}


@router.get("/salesforce/callback")
async def salesforce_callback(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Handle Salesforce OAuth callback"""
    code = request.query_params.get("code")
    
    if not code:
        raise HTTPException(status_code=400, detail="No authorization code")
    
    # Exchange code for tokens
    token_url = "https://login.salesforce.com/services/oauth2/token"
    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": settings.SF_CLIENT_ID,
        "client_secret": settings.SF_CLIENT_SECRET,
        "redirect_uri": settings.SF_CALLBACK_URL,
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, data=token_data)
        
        if response.status_code != 200:
            logger.error(f"Token exchange failed: {response.text}")
            raise HTTPException(status_code=500, detail="Failed to exchange code")
        
        token_response = response.json()
    
    # Extract tokens
    access_token = token_response.get("access_token")
    refresh_token = token_response.get("refresh_token")
    instance_url = token_response.get("instance_url")
    
    if not access_token or not instance_url:
        raise HTTPException(status_code=500, detail="Invalid token response")
    
    # Get user info from Salesforce
    identity_url = token_response.get("id")
    async with httpx.AsyncClient() as client:
        id_response = await client.get(
            identity_url,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        if id_response.status_code == 200:
            user_info = id_response.json()
            email = user_info.get("email")
            org_id = user_info.get("organization_id")
        else:
            email = None
            org_id = None
    
    # Find or create user
    if email:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        
        if user:
            # Update existing user with SF credentials
            user.sf_org_id = org_id
            user.sf_instance_url = instance_url
            user.sf_access_token = access_token
            user.sf_refresh_token = refresh_token
        else:
            # Create new user
            user = User(
                email=email,
                sf_org_id=org_id,
                sf_instance_url=instance_url,
                sf_access_token=access_token,
                sf_refresh_token=refresh_token,
                display_name=user_info.get("display_name", email),
            )
            db.add(user)
        
        await db.commit()
        
        return RedirectResponse(url="/config?success=true")
    
    else:
        raise HTTPException(status_code=500, detail="Could not retrieve user email")


@router.post("/salesforce/refresh/{user_id}")
async def refresh_salesforce_token(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Refresh Salesforce access token"""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user or not user.sf_refresh_token:
        raise HTTPException(status_code=404, detail="User not found or no refresh token")
    
    # Refresh token
    token_url = "https://login.salesforce.com/services/oauth2/token"
    token_data = {
        "grant_type": "refresh_token",
        "refresh_token": user.sf_refresh_token,
        "client_id": settings.SF_CLIENT_ID,
        "client_secret": settings.SF_CLIENT_SECRET,
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, data=token_data)
        
        if response.status_code != 200:
            logger.error(f"Token refresh failed: {response.text}")
            raise HTTPException(status_code=500, detail="Failed to refresh token")
        
        token_response = response.json()
    
    # Update user with new access token
    user.sf_access_token = token_response.get("access_token")
    if token_response.get("instance_url"):
        user.sf_instance_url = token_response.get("instance_url")
    
    await db.commit()
    
    return {"status": "success", "message": "Token refreshed"}

from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.database import get_db
from app.models import User, Session, Message, GuardrailEvent
from app.config import settings
from app.services.agent import AgentService
from app.services.sf_tools import SalesforceTools
from app.services.guardrails import InputClassifier, OutputValidator, check_guardrails
from twilio.rest import Client

logger = logging.getLogger(__name__)
router = APIRouter()

# Twilio client
twilio_client = None
if settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN:
    twilio_client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


class WhatsAppWebhookPayload(BaseModel):
    object: Optional[str] = None
    entry: Optional[List[dict]] = None


@router.get("/webhook")
async def verify_webhook(request: Request):
    """Verify WhatsApp webhook (Meta requirements)"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    
    if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("WhatsApp webhook verified")
        return int(challenge) if challenge else None
    else:
        raise HTTPException(status_code=403, detail="Invalid verification token")


@router.post("/webhook")
async def receive_whatsapp_message(
    payload: WhatsAppWebhookPayload,
    db: AsyncSession = Depends(get_db)
):
    """Receive and process WhatsApp messages"""
    try:
        # Extract message from webhook payload
        if not payload.entry or not payload.entry[0].get("changes"):
            return {"status": "ok", "message": "No message data"}
        
        changes = payload.entry[0]["changes"]
        if not changes or not changes[0].get("value", {}).get("messages"):
            return {"status": "ok", "message": "No messages"}
        
        message_data = changes[0]["value"]["messages"][0]
        from_number = message_data.get("from")
        message_text = message_data.get("text", {}).get("body", "")
        
        if not from_number or not message_text:
            return {"status": "ok", "message": "Incomplete message"}
        
        logger.info(f"Received message from {from_number}: {message_text[:50]}")
        
        # Find or create user
        result = await db.execute(select(User).where(User.phone == from_number))
        user = result.scalar_one_or_none()
        
        if not user:
            # Create new user with default config
            user = User(
                phone=from_number,
                display_name=f"User {from_number}",
                config={
                    "tone": "professional",
                    "response_length": "balanced",
                    "allowed_objects": ["Opportunity", "Contact", "Account", "Lead", "Task"],
                    "allowed_actions": ["read", "create", "update"],
                }
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            logger.info(f"Created new user: {from_number}")
        
        # Check if user has Salesforce credentials
        if not user.sf_access_token:
            await send_whatsapp_message(
                from_number,
                "Hi! I'm your Salesforce assistant. Please connect your Salesforce account first:\n"
                "https://yourdomain.com/auth/salesforce"
            )
            return {"status": "ok"}
        
        # Get or create session
        result = await db.execute(
            select(Session)
            .where(Session.user_id == user.id)
            .where(Session.channel == "whatsapp")
            .order_by(Session.started_at.desc())
            .limit(1)
        )
        session = result.scalar_one_or_none()
        
        if not session:
            session = Session(user_id=user.id, channel="whatsapp")
            db.add(session)
            await db.commit()
            await db.refresh(session)
        
        # Load conversation history (last 20 messages)
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session.id)
            .order_by(Message.created_at.desc())
            .limit(20)
        )
        history_messages = list(reversed(result.scalars().all()))
        
        conversation_history = [
            {"role": msg.role, "content": msg.content}
            for msg in history_messages
            if msg.content
        ]
        
        # Guardrails - input classification
        input_classifier = InputClassifier()
        output_validator = OutputValidator()
        
        is_allowed, block_reason = check_guardrails(message_text, input_classifier, output_validator)
        
        if not is_allowed:
            # Log guardrail event
            event = GuardrailEvent(
                user_id=user.id,
                layer="input_classifier",
                action="message_blocked",
                blocked=True,
                reason=block_reason
            )
            db.add(event)
            await db.commit()
            
            response_text = "I can only help with Salesforce CRM tasks. How can I assist you with your CRM today?"
        else:
            # Initialize Salesforce tools
            sf_tools = SalesforceTools(
                access_token=user.sf_access_token,
                instance_url=user.sf_instance_url,
                allowed_objects=user.config.get("allowed_objects", [])
            )
            
            # Initialize agent
            agent = AgentService(user.config, sf_tools)
            
            # Process message
            result_data = await agent.process_message(message_text, conversation_history)
            response_text = result_data["response"]
            tool_calls = result_data["tool_calls"]
            latency_ms = result_data["latency_ms"]
            
            # Log tool calls to guardrail events
            if tool_calls:
                for tool_call in tool_calls:
                    event = GuardrailEvent(
                        user_id=user.id,
                        layer="tool_call",
                        action=tool_call["name"],
                        blocked=False,
                        reason=str(tool_call.get("arguments", {}))
                    )
                    db.add(event)
        
        # Save user message
        user_msg = Message(
            session_id=session.id,
            role="user",
            content=message_text,
        )
        db.add(user_msg)
        
        # Save assistant response
        assistant_msg = Message(
            session_id=session.id,
            role="assistant",
            content=response_text,
            latency_ms=latency_ms if 'latency_ms' in locals() else None,
            tool_calls=tool_calls if 'tool_calls' in locals() else None,
        )
        db.add(assistant_msg)
        
        await db.commit()
        
        # Send response via WhatsApp
        await send_whatsapp_message(from_number, response_text)
        
        return {"status": "ok", "response": response_text[:100]}
        
    except Exception as e:
        logger.error(f"Webhook error: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


async def send_whatsapp_message(to: str, message: str):
    """Send WhatsApp message via Twilio"""
    if not twilio_client:
        logger.warning("Twilio client not configured")
        return
    
    try:
        twilio_client.messages.create(
            from_=f"whatsapp:{settings.TWILIO_WHATSAPP_NUMBER}",
            to=f"whatsapp:{to}",
            body=message
        )
        logger.info(f"Sent WhatsApp message to {to}")
    except Exception as e:
        logger.error(f"Failed to send WhatsApp message: {e}")

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from app.database import get_db
from app.models import User
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/config", response_class=HTMLResponse)
async def config_page(request: Request, db: AsyncSession = Depends(get_db)):
    """Basic user configuration page"""
    
    # Get first user for demo (in production, use proper auth)
    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    
    if not user:
        return HTMLResponse(content="<h1>No users found. Connect Salesforce first.</h1>")
    
    config = user.config or {}
    success = request.query_params.get("success") == "true"
    
    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>SF Sidekick - Configuration</title>
        <style>
            * {{
                margin: 0;
                padding: 0;
                box-sizing: border-box;
            }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                min-height: 100vh;
                padding: 2rem;
            }}
            .container {{
                max-width: 600px;
                margin: 0 auto;
                background: white;
                border-radius: 12px;
                box-shadow: 0 20px 60px rgba(0,0,0,0.3);
                padding: 2rem;
            }}
            h1 {{
                color: #333;
                margin-bottom: 0.5rem;
            }}
            .success {{
                background: #10b981;
                color: white;
                padding: 1rem;
                border-radius: 8px;
                margin-bottom: 1.5rem;
            }}
            .form-group {{
                margin-bottom: 1.5rem;
            }}
            label {{
                display: block;
                font-weight: 600;
                color: #333;
                margin-bottom: 0.5rem;
            }}
            input, select {{
                width: 100%;
                padding: 0.75rem;
                border: 2px solid #e5e7eb;
                border-radius: 8px;
                font-size: 1rem;
                transition: border-color 0.2s;
            }}
            input:focus, select:focus {{
                outline: none;
                border-color: #667eea;
            }}
            .checkbox-group {{
                display: grid;
                grid-template-columns: repeat(2, 1fr);
                gap: 0.75rem;
            }}
            .checkbox-item {{
                display: flex;
                align-items: center;
                gap: 0.5rem;
            }}
            .checkbox-item input {{
                width: auto;
            }}
            button {{
                width: 100%;
                padding: 1rem;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 1.125rem;
                font-weight: 600;
                cursor: pointer;
                transition: transform 0.2s;
            }}
            button:hover {{
                transform: translateY(-2px);
            }}
            .info {{
                background: #f3f4f6;
                padding: 1rem;
                border-radius: 8px;
                margin-top: 1.5rem;
                font-size: 0.875rem;
                color: #6b7280;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🚀 SF Sidekick Configuration</h1>
            <p style="color: #6b7280; margin-bottom: 1.5rem;">User: {user.display_name or 'Unknown'}</p>
            
            {f'<div class="success">✅ Salesforce connected successfully!</div>' if success else ''}
            
            <form id="configForm">
                <div class="form-group">
                    <label for="displayName">Display Name</label>
                    <input type="text" id="displayName" value="{user.display_name or ''}" placeholder="Your name">
                </div>
                
                <div class="form-group">
                    <label for="tone">Assistant Tone</label>
                    <select id="tone">
                        <option value="casual" {'selected' if config.get('tone') == 'casual' else ''}>Casual & Friendly</option>
                        <option value="professional" {'selected' if config.get('tone') == 'professional' else ''}>Professional</option>
                        <option value="formal" {'selected' if config.get('tone') == 'formal' else ''}>Formal</option>
                    </select>
                </div>
                
                <div class="form-group">
                    <label for="responseLength">Response Length</label>
                    <select id="responseLength">
                        <option value="brief" {'selected' if config.get('response_length') == 'brief' else ''}>Brief (1-2 sentences)</option>
                        <option value="balanced" {'selected' if config.get('response_length') == 'balanced' else ''}>Balanced</option>
                        <option value="detailed" {'selected' if config.get('response_length') == 'detailed' else ''}>Detailed</option>
                    </select>
                </div>
                
                <div class="form-group">
                    <label>Allowed Salesforce Objects</label>
                    <div class="checkbox-group">
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Account" {'checked' if 'Account' in config.get('allowed_objects', []) else ''}>
                            Account
                        </label>
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Contact" {'checked' if 'Contact' in config.get('allowed_objects', []) else ''}>
                            Contact
                        </label>
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Opportunity" {'checked' if 'Opportunity' in config.get('allowed_objects', []) else ''}>
                            Opportunity
                        </label>
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Lead" {'checked' if 'Lead' in config.get('allowed_objects', []) else ''}>
                            Lead
                        </label>
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Task" {'checked' if 'Task' in config.get('allowed_objects', []) else ''}>
                            Task
                        </label>
                        <label class="checkbox-item">
                            <input type="checkbox" name="objects" value="Event" {'checked' if 'Event' in config.get('allowed_objects', []) else ''}>
                            Event
                        </label>
                    </div>
                </div>
                
                <button type="submit">Save Configuration</button>
            </form>
            
            <div class="info">
                <strong>ℹ️ Note:</strong> Configuration applies to your WhatsApp assistant. Delete always disabled for security.
            </div>
        </div>
        
        <script>
            document.getElementById('configForm').addEventListener('submit', async (e) => {{
                e.preventDefault();
                
                const data = {{
                    displayName: document.getElementById('displayName').value,
                    tone: document.getElementById('tone').value,
                    responseLength: document.getElementById('responseLength').value,
                    allowedObjects: Array.from(document.querySelectorAll('input[name="objects"]:checked')).map(cb => cb.value)
                }};
                
                try {{
                    const response = await fetch('/api/config', {{
                        method: 'POST',
                        headers: {{'Content-Type': 'application/json'}},
                        body: JSON.stringify(data)
                    }});
                    
                    if (response.ok) {{
                        alert('✅ Configuration saved successfully!');
                    }} else {{
                        alert('❌ Failed to save configuration');
                    }}
                }} catch (error) {{
                    alert('❌ Error: ' + error.message);
                }}
            }});
        </script>
    </body>
    </html>
    """
    
    return HTMLResponse(content=html)


@router.post("/api/config")
async def update_config(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Update user configuration"""
    data = await request.json()
    
    # Get first user for demo
    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Update config
    user.display_name = data.get("displayName", user.display_name)
    user.config = {
        "tone": data.get("tone", "professional"),
        "response_length": data.get("responseLength", "balanced"),
        "allowed_objects": data.get("allowedObjects", []),
        "allowed_actions": user.config.get("allowed_actions", ["read", "create", "update"]),
    }
    
    await db.commit()
    
    return {"status": "success", "message": "Configuration updated"}

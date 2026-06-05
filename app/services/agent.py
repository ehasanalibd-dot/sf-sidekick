from openai import OpenAI
from typing import Optional
import json
import logging
from app.config import settings
from app.services.sf_tools import SalesforceTools, get_tool_definitions

logger = logging.getLogger(__name__)


class AgentService:
    """AI Agent service using OpenRouter LLM with Salesforce tools"""
    
    def __init__(self, user_config: dict, sf_tools: SalesforceTools):
        self.client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.OPENROUTER_API_KEY,
        )
        self.user_config = user_config
        self.sf_tools = sf_tools
        self.tools = get_tool_definitions()
        
        # Build system prompt based on user config
        tone = user_config.get("tone", "professional")
        response_length = user_config.get("response_length", "balanced")
        
        self.system_prompt = f"""You are a Salesforce CRM assistant for a sales representative. You help with Salesforce tasks only.

TONE: {tone}
RESPONSE LENGTH: {response_length}

CAPABILITIES:
- Query Salesforce records (accounts, contacts, opportunities, leads)
- Create and update records
- Search contacts
- List opportunities by stage
- Log activities (calls, emails, meetings)
- Get object metadata

CONSTRAINTS:
- ONLY help with Salesforce CRM tasks
- Do NOT provide general information unrelated to Salesforce
- Do NOT execute code, browse the web, or access files
- If asked about non-Salesforce topics, politely decline

SAFETY:
- Always confirm before creating/updating records
- Respect user's object permissions
- Never expose sensitive data

Be helpful, concise, and focused on improving the sales rep's productivity."""
    
    async def process_message(
        self,
        message: str,
        conversation_history: list[dict]
    ) -> dict:
        """Process a user message and return response with optional tool calls
        
        Returns:
            {
                "response": str,
                "tool_calls": list[dict] | None,
                "latency_ms": int
            }
        """
        import time
        start = time.time()
        
        # Build messages array
        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(conversation_history)
        messages.append({"role": "user", "content": message})
        
        try:
            # First call - may include tool calls
            response = self.client.chat.completions.create(
                model="anthropic/claude-3.5-sonnet",
                messages=messages,
                tools=self.tools if self.tools else None,
                tool_choice="auto",
            )
            
            assistant_message = response.choices[0].message
            
            # Handle tool calls
            if assistant_message.tool_calls:
                tool_results = []
                for tool_call in assistant_message.tool_calls:
                    function_name = tool_call.function.name
                    function_args = json.loads(tool_call.function.arguments)
                    
                    # Execute the tool
                    tool_method = getattr(self.sf_tools, function_name, None)
                    if tool_method:
                        try:
                            result = tool_method(**function_args)
                            tool_results.append({
                                "tool_call_id": tool_call.id,
                                "role": "tool",
                                "name": function_name,
                                "content": json.dumps(result)
                            })
                        except Exception as e:
                            logger.error(f"Tool execution error: {e}")
                            tool_results.append({
                                "tool_call_id": tool_call.id,
                                "role": "tool",
                                "name": function_name,
                                "content": json.dumps({"error": str(e)})
                            })
                
                # Add assistant message with tool calls
                messages.append({
                    "role": "assistant",
                    "content": assistant_message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments
                            }
                        }
                        for tc in assistant_message.tool_calls
                    ]
                })
                
                # Add tool results
                messages.extend(tool_results)
                
                # Second call with tool results
                response = self.client.chat.completions.create(
                    model="anthropic/claude-3.5-sonnet",
                    messages=messages,
                    tools=self.tools,
                )
                
                final_message = response.choices[0].message
                
                latency_ms = int((time.time() - start) * 1000)
                
                return {
                    "response": final_message.content or "",
                    "tool_calls": [
                        {
                            "name": tc.function.name,
                            "arguments": json.loads(tc.function.arguments)
                        }
                        for tc in assistant_message.tool_calls
                    ],
                    "latency_ms": latency_ms
                }
            else:
                # No tool calls, just return the response
                latency_ms = int((time.time() - start) * 1000)
                return {
                    "response": assistant_message.content or "",
                    "tool_calls": None,
                    "latency_ms": latency_ms
                }
                
        except Exception as e:
            logger.error(f"Agent service error: {e}")
            latency_ms = int((time.time() - start) * 1000)
            return {
                "response": "I'm having trouble processing your request. Please try again.",
                "tool_calls": None,
                "latency_ms": latency_ms
            }

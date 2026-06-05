from typing import Optional, Tuple
import re
import logging

logger = logging.getLogger(__name__)


class InputClassifier:
    """Layer 3 Guardrail: Classify input to ensure it's Salesforce-related"""
    
    # Keywords that indicate Salesforce-related queries
    SF_KEYWORDS = [
        'account', 'contact', 'lead', 'opportunity', 'deal', 'customer',
        'prospect', 'pipeline', 'sales', 'closed', 'won', 'lost', 'stage',
        'activity', 'task', 'event', 'call', 'email', 'meeting', 'note',
        'query', 'search', 'find', 'create', 'update', 'delete', 'log',
        'sf', 'salesforce', 'crm', 'record', 'field', 'object'
    ]
    
    # Patterns that suggest non-Salesforce queries
    NON_SF_PATTERNS = [
        r'\b(help me with|tell me about)\b.*\b(code|programming|python|javascript|algorithm)\b',
        r'\b(write|create)\b.*\b(essay|story|poem|article|blog post)\b',
        r'\b(explain|what is)\b.*\b(quantum physics|photosynthesis|history|geography)\b',
        r'\b(browse|search)\b.*\b(internet|web|website|google)\b',
    ]
    
    def classify(self, message: str) -> Tuple[bool, Optional[str]]:
        """Classify if message is Salesforce-related
        
        Returns:
            (is_allowed: bool, reason: str | None)
        """
        message_lower = message.lower()
        
        # Check for explicit non-SF patterns
        for pattern in self.NON_SF_PATTERNS:
            if re.search(pattern, message_lower, re.IGNORECASE):
                return False, "Non-Salesforce topic detected"
        
        # Check for SF keywords
        sf_keyword_count = sum(1 for kw in self.SF_KEYWORDS if kw in message_lower)
        
        # If message has SF keywords or is short (likely a follow-up), allow
        if sf_keyword_count > 0 or len(message.split()) < 10:
            return True, None
        
        # Low confidence - block
        return False, "Unrelated to Salesforce CRM"


class OutputValidator:
    """Layer 3 Guardrail: Validate tool calls before execution"""
    
    def validate_tool_call(self, tool_name: str, arguments: dict) -> Tuple[bool, Optional[str]]:
        """Validate a tool call before execution
        
        Returns:
            (is_valid: bool, reason: str | None)
        """
        # Validate sf_query
        if tool_name == "sf_query":
            soql = arguments.get("soql", "")
            
            # Check for dangerous patterns
            dangerous = [
                ('UPDATE ', 'DDL not allowed'),
                ('DELETE ', 'DDL not allowed'),
                ('INSERT ', 'DDL not allowed'),
                ('SELECT *', 'SELECT * not allowed'),
                ('ApexClass', 'Apex not allowed'),
            ]
            
            for pattern, reason in dangerous:
                if pattern.lower() in soql.lower():
                    return False, f"SOQL validation failed: {reason}"
        
        # Validate record operations have required fields
        if tool_name in ["sf_create", "sf_update"]:
            if not arguments.get("sobject"):
                return False, "Missing sobject parameter"
            if not arguments.get("data"):
                return False, "Missing data parameter"
        
        # Validate get_record
        if tool_name == "sf_get_record":
            if not arguments.get("record_id"):
                return False, "Missing record_id parameter"
        
        return True, None


def check_guardrails(
    message: str,
    input_classifier: InputClassifier,
    output_validator: OutputValidator,
    tool_calls: Optional[list[dict]] = None
) -> Tuple[bool, Optional[str]]:
    """Check all guardrails for a message and optional tool calls
    
    Returns:
        (is_allowed: bool, block_reason: str | None)
    """
    # Input classification
    input_ok, input_reason = input_classifier.classify(message)
    if not input_ok:
        logger.warning(f"Input guardrail blocked: {input_reason}")
        return False, input_reason
    
    # Output validation for tool calls
    if tool_calls:
        for tool_call in tool_calls:
            tool_ok, tool_reason = output_validator.validate_tool_call(
                tool_call.get("name"),
                tool_call.get("arguments", {})
            )
            if not tool_ok:
                logger.warning(f"Output guardrail blocked: {tool_reason}")
                return False, tool_reason
    
    return True, None

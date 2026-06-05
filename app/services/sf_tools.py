from simple_salesforce import Salesforce
from typing import Any, Optional
import re
import logging

logger = logging.getLogger(__name__)


class SalesforceTools:
    """Salesforce CRM tools for the agent - 8 core operations"""
    
    def __init__(self, access_token: str, instance_url: str, allowed_objects: list[str]):
        self.sf = Salesforce(
            instance_url=instance_url,
            session_id=access_token,
        )
        self.allowed_objects = [obj.lower() for obj in allowed_objects]
    
    def _check_object_allowed(self, sobject: str) -> bool:
        """Check if object is in user's allowlist"""
        return sobject.lower() in self.allowed_objects
    
    def _sanitize_soql(self, soql: str) -> Optional[str]:
        """Sanitize SOQL query - prevent DDL, Apex, SELECT *"""
        # Block dangerous operations
        dangerous_patterns = [
            r'\bUPDATE\b', r'\bDELETE\b', r'\bINSERT\b', r'\bUPSERT\b',
            r'\bCREATE\b', r'\bALTER\b', r'\bDROP\b', r'\bTRUNCATE\b',
            r'ApexClass', r'StaticResource', r'Flow'
        ]
        
        for pattern in dangerous_patterns:
            if re.search(pattern, soql, re.IGNORECASE):
                logger.warning(f"Blocked SOQL pattern: {pattern} in query: {soql}")
                return None
        
        # Block SELECT *
        if re.search(r'SELECT\s+\*', soql, re.IGNORECASE):
            logger.warning(f"Blocked SELECT * in query: {soql}")
            return None
        
        # Extract object name and check allowlist
        match = re.search(r'FROM\s+(\w+)', soql, re.IGNORECASE)
        if match:
            obj_name = match.group(1)
            if not self._check_object_allowed(obj_name):
                logger.warning(f"Object {obj_name} not in allowlist")
                return None
        
        return soql
    
    def sf_query(self, soql: str) -> dict[str, Any]:
        """Execute a SOQL query against Salesforce.
        
        Args:
            soql: SOQL query string (e.g., "SELECT Id, Name FROM Account LIMIT 10")
            
        Returns:
            Query results with records
        """
        sanitized = self._sanitize_soql(soql)
        if sanitized is None:
            return {"error": "Query blocked by security policy"}
        
        try:
            result = self.sf.query(sanitized)
            return {
                "totalSize": result.get("totalSize", 0),
                "done": result.get("done", True),
                "records": result.get("records", [])
            }
        except Exception as e:
            logger.error(f"SOQL query error: {e}")
            return {"error": str(e)}
    
    def sf_get_record(self, sobject: str, record_id: str) -> dict[str, Any]:
        """Get a specific Salesforce record by ID.
        
        Args:
            sobject: Salesforce object type (e.g., "Contact")
            record_id: The record's Salesforce ID
            
        Returns:
            Record data
        """
        if not self._check_object_allowed(sobject):
            return {"error": f"Object {sobject} not allowed"}
        
        try:
            record = self.sf.get(sobject, record_id)
            return record
        except Exception as e:
            logger.error(f"Get record error: {e}")
            return {"error": str(e)}
    
    def sf_create(self, sobject: str, data: dict[str, Any]) -> dict[str, Any]:
        """Create a new Salesforce record.
        
        Args:
            sobject: Salesforce object type (e.g., "Contact")
            data: Field name-value pairs for the new record
            
        Returns:
            Created record ID and success status
        """
        if not self._check_object_allowed(sobject):
            return {"error": f"Object {sobject} not allowed"}
        
        try:
            result = self.sf.create(sobject, data)
            return {"success": True, "id": result.get("id")}
        except Exception as e:
            logger.error(f"Create record error: {e}")
            return {"error": str(e)}
    
    def sf_update(self, sobject: str, record_id: str, data: dict[str, Any]) -> dict[str, Any]:
        """Update an existing Salesforce record.
        
        Args:
            sobject: Salesforce object type (e.g., "Opportunity")
            record_id: The record's Salesforce ID
            data: Field name-value pairs to update
            
        Returns:
            Success status
        """
        if not self._check_object_allowed(sobject):
            return {"error": f"Object {sobject} not allowed"}
        
        try:
            result = self.sf.update(sobject, record_id, data)
            return {"success": True, "status_code": result}
        except Exception as e:
            logger.error(f"Update record error: {e}")
            return {"error": str(e)}
    
    def sf_search_contacts(self, search_term: str) -> dict[str, Any]:
        """Search for contacts by name, email, or phone.
        
        Args:
            search_term: Text to search for in contact name/email/phone
            
        Returns:
            List of matching contacts
        """
        if not self._check_object_allowed("Contact"):
            return {"error": "Contact search not allowed"}
        
        try:
            # Use SOQL LIKE search
            soql = f"""
                SELECT Id, Name, Email, Phone, Title, Account.Name
                FROM Contact
                WHERE Name LIKE '%{search_term}%'
                OR Email LIKE '%{search_term}%'
                OR Phone LIKE '%{search_term}%'
                LIMIT 10
            """
            result = self.sf.query(soql)
            return {
                "totalSize": result.get("totalSize", 0),
                "records": result.get("records", [])
            }
        except Exception as e:
            logger.error(f"Search contacts error: {e}")
            return {"error": str(e)}
    
    def sf_list_opportunities(self, stage: Optional[str] = None) -> dict[str, Any]:
        """List opportunities, optionally filtered by stage.
        
        Args:
            stage: Optional stage name filter (e.g., "Prospecting")
            
        Returns:
            List of opportunities
        """
        if not self._check_object_allowed("Opportunity"):
            return {"error": "Opportunity listing not allowed"}
        
        try:
            soql = "SELECT Id, Name, StageName, Amount, CloseDate, Owner.Name FROM Opportunity"
            if stage:
                soql += f" WHERE StageName = '{stage}'"
            soql += " LIMIT 50"
            
            result = self.sf.query(soql)
            return {
                "totalSize": result.get("totalSize", 0),
                "records": result.get("records", [])
            }
        except Exception as e:
            logger.error(f"List opportunities error: {e}")
            return {"error": str(e)}
    
    def sf_log_activity(
        self,
        subject: str,
        who_id: Optional[str] = None,
        what_id: Optional[str] = None,
        description: Optional[str] = None
    ) -> dict[str, Any]:
        """Log a task/activity in Salesforce.
        
        Args:
            subject: Activity subject/title
            who_id: Contact or Lead ID (person related)
            what_id: Object ID (Account, Opportunity, etc.)
            description: Optional detailed description
            
        Returns:
            Created task ID
        """
        if not self._check_object_allowed("Task"):
            return {"error": "Activity logging not allowed"}
        
        try:
            data = {
                "Subject": subject,
                "Status": "Completed",
                "ActivityDate": None,  # Today
            }
            if who_id:
                data["WhoId"] = who_id
            if what_id:
                data["WhatId"] = what_id
            if description:
                data["Description"] = description
            
            result = self.sf.create("Task", data)
            return {"success": True, "id": result.get("id")}
        except Exception as e:
            logger.error(f"Log activity error: {e}")
            return {"error": str(e)}
    
    def sf_describe_object(self, sobject: str) -> dict[str, Any]:
        """Get metadata about a Salesforce object (fields, relationships).
        
        Args:
            sobject: Salesforce object type (e.g., "Account")
            
        Returns:
            Object metadata including fields
        """
        if not self._check_object_allowed(sobject):
            return {"error": f"Object {sobject} not allowed"}
        
        try:
            describe = self.sf.describe(sobject)
            # Simplify to key fields
            fields = []
            for field in describe.get("fields", [])[:50]:  # Limit to 50 fields
                fields.append({
                    "name": field.get("name"),
                    "type": field.get("type"),
                    "label": field.get("label"),
                    "required": not field.get("nillable", True),
                })
            
            return {
                "name": describe.get("name"),
                "label": describe.get("label"),
                "fields": fields
            }
        except Exception as e:
            logger.error(f"Describe object error: {e}")
            return {"error": str(e)}


def get_tool_definitions() -> list[dict]:
    """Get OpenAI function calling tool definitions for SF tools"""
    return [
        {
            "type": "function",
            "function": {
                "name": "sf_query",
                "description": "Execute a SOQL query against Salesforce. Use for searching, filtering, and retrieving records.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "soql": {
                            "type": "string",
                            "description": "SOQL query string (e.g., 'SELECT Id, Name FROM Account WHERE Name LIKE \\'%Acme%\\' LIMIT 10')"
                        }
                    },
                    "required": ["soql"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_get_record",
                "description": "Get a specific Salesforce record by its ID",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sobject": {
                            "type": "string",
                            "description": "Salesforce object type (e.g., 'Contact', 'Opportunity')"
                        },
                        "record_id": {
                            "type": "string",
                            "description": "The Salesforce record ID (18-character ID)"
                        }
                    },
                    "required": ["sobject", "record_id"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_create",
                "description": "Create a new Salesforce record",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sobject": {
                            "type": "string",
                            "description": "Salesforce object type to create"
                        },
                        "data": {
                            "type": "object",
                            "description": "Field name-value pairs for the new record"
                        }
                    },
                    "required": ["sobject", "data"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_update",
                "description": "Update an existing Salesforce record",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sobject": {
                            "type": "string",
                            "description": "Salesforce object type"
                        },
                        "record_id": {
                            "type": "string",
                            "description": "The record ID to update"
                        },
                        "data": {
                            "type": "object",
                            "description": "Field name-value pairs to update"
                        }
                    },
                    "required": ["sobject", "record_id", "data"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_search_contacts",
                "description": "Search for contacts by name, email, or phone number",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "search_term": {
                            "type": "string",
                            "description": "Text to search for in contact fields"
                        }
                    },
                    "required": ["search_term"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_list_opportunities",
                "description": "List opportunities, optionally filtered by stage",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "stage": {
                            "type": "string",
                            "description": "Optional stage name filter (e.g., 'Prospecting', 'Closed Won')"
                        }
                    },
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_log_activity",
                "description": "Log a task or activity in Salesforce (calls, emails, meetings)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subject": {
                            "type": "string",
                            "description": "Activity subject/title"
                        },
                        "who_id": {
                            "type": "string",
                            "description": "Contact or Lead ID (person-related activity)"
                        },
                        "what_id": {
                            "type": "string",
                            "description": "Related object ID (Account, Opportunity, etc.)"
                        },
                        "description": {
                            "type": "string",
                            "description": "Detailed activity description"
                        }
                    },
                    "required": ["subject"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "sf_describe_object",
                "description": "Get metadata about a Salesforce object (available fields, field types)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "sobject": {
                            "type": "string",
                            "description": "Salesforce object type (e.g., 'Account', 'Lead')"
                        }
                    },
                    "required": ["sobject"]
                }
            }
        }
    ]

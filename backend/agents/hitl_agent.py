"""
HITL (Human-in-the-Loop) Agent Implementation
Handles human intervention decisions based on protocols
"""
from typing import Any, Dict, List, Optional
from datetime import datetime
from autogen_core import MessageContext
from .base_agent import BaseAgentImpl, AgentConfig, AgentMessage
from .protocols import ProtocolEngine, ProtocolType

class HITLDecision(dict):
    """HITL decision result"""
    def __init__(self, requires_human: bool, reason: str, confidence: float = 1.0, **kwargs):
        super().__init__({
            "requires_human": requires_human,
            "reason": reason, 
            "confidence": confidence,
            "timestamp": datetime.utcnow().isoformat(),
            **kwargs
        })

class HITLAgent(BaseAgentImpl):
    """
    Human-in-the-Loop Agent
    - Communicates with humans when needed
    - Understands human intent and context
    - Decides if HITL is required based on protocols
    - Works with HITL Protocol for decision making
    """
    
    def __init__(self, protocol_engine: ProtocolEngine):
        config = AgentConfig(
            agent_type="hitl_agent",
            name="HITL Agent",
            description="Human-in-the-loop decision making agent",
            protocols=["hitl_protocol"]
        )
        super().__init__(config)
        self.protocol_engine = protocol_engine
        self.pending_human_requests = {}
        self.human_responses = {}
        
    async def handle_message(self, message: AgentMessage, ctx: MessageContext) -> Any:
        """Handle incoming messages"""
        await self.log_to_memory("message_received", {
            "from": message.sender_id,
            "type": message.message_type,
            "content_keys": list(message.content.keys())
        })
        
        if message.message_type == "evaluate_hitl_need":
            return await self._evaluate_hitl_need(message.content)
        elif message.message_type == "request_human_input":
            return await self._request_human_input(message.content)
        elif message.message_type == "human_response":
            return await self._process_human_response(message.content)
        elif message.message_type == "get_human_intent":
            return await self._get_human_intent(message.content)
        else:
            return {"error": f"Unknown message type: {message.message_type}"}
    
    async def _evaluate_hitl_need(self, content: Dict[str, Any]) -> HITLDecision:
        """Evaluate if human intervention is needed"""
        await self.update_state("evaluating", "hitl_evaluation")
        
        context = {
            "task": content.get("task", {}),
            "complexity": content.get("complexity", 0),
            "uncertainty": content.get("uncertainty", 0),
            "error_count": content.get("error_count", 0),
            "user_request_human": content.get("user_request_human", False)
        }
        
        # Use protocol engine to evaluate
        protocol_result = await self.protocol_engine.evaluate_protocol(
            "default_hitl", context
        )
        
        requires_human = protocol_result.get("action") == "require_human_input"
        reason = f"Protocol evaluation: {protocol_result.get('matched_rule', 'no_match')}"
        
        if requires_human:
            confidence = 0.9 if protocol_result.get("matched_rule") else 0.5
        else:
            confidence = 0.8
        
        decision = HITLDecision(
            requires_human=requires_human,
            reason=reason,
            confidence=confidence,
            protocol_result=protocol_result
        )
        
        await self.log_to_memory("hitl_decision", {
            "decision": decision,
            "context": context
        })
        
        await self.update_state("idle")
        return decision
    
    async def _request_human_input(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Request input from human"""
        request_id = content.get("request_id", f"req_{datetime.utcnow().timestamp()}")
        
        human_request = {
            "request_id": request_id,
            "task": content.get("task", {}),
            "question": content.get("question", "Human input required"),
            "context": content.get("context", {}),
            "options": content.get("options", []),
            "urgency": content.get("urgency", "normal"),
            "requested_at": datetime.utcnow().isoformat(),
            "status": "pending"
        }
        
        self.pending_human_requests[request_id] = human_request
        
        await self.log_to_memory("human_input_requested", {
            "request_id": request_id,
            "question": human_request["question"],
            "urgency": human_request["urgency"]
        })
        
        # In a real implementation, this would notify the human via UI/notification
        print(f"[HITL] Human input requested: {human_request['question']}")
        print(f"[HITL] Request ID: {request_id}")
        
        return {
            "request_id": request_id,
            "status": "pending",
            "message": "Human input request sent"
        }
    
    async def _process_human_response(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Process response from human"""
        request_id = content.get("request_id")
        response = content.get("response")
        
        if request_id not in self.pending_human_requests:
            return {"error": f"Request {request_id} not found"}
        
        # Update request status
        self.pending_human_requests[request_id]["status"] = "completed"
        self.pending_human_requests[request_id]["response"] = response
        self.pending_human_requests[request_id]["completed_at"] = datetime.utcnow().isoformat()
        
        # Store in responses
        self.human_responses[request_id] = {
            "request": self.pending_human_requests[request_id],
            "response": response,
            "processed_at": datetime.utcnow().isoformat()
        }
        
        await self.log_to_memory("human_response_received", {
            "request_id": request_id,
            "response_type": type(response).__name__,
            "response_length": len(str(response))
        })
        
        return {
            "request_id": request_id,
            "status": "processed",
            "response": response
        }
    
    async def _get_human_intent(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Parse and understand human intent from natural language"""
        user_input = content.get("user_input", "")
        context = content.get("context", {})
        
        # Simple intent parsing (in practice, use NLP/LLM)
        intent = await self._parse_intent(user_input, context)
        
        await self.log_to_memory("intent_parsed", {
            "user_input_length": len(user_input),
            "detected_intent": intent.get("intent"),
            "confidence": intent.get("confidence")
        })
        
        return intent
    
    async def _parse_intent(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Parse user intent - simplified implementation"""
        user_input_lower = user_input.lower()
        
        # Simple keyword-based intent detection
        if any(word in user_input_lower for word in ["create", "make", "build", "generate"]):
            return {
                "intent": "create_task",
                "confidence": 0.8,
                "entities": self._extract_entities(user_input),
                "raw_input": user_input
            }
        elif any(word in user_input_lower for word in ["stop", "cancel", "abort"]):
            return {
                "intent": "cancel_task",
                "confidence": 0.9,
                "entities": {},
                "raw_input": user_input
            }
        elif any(word in user_input_lower for word in ["status", "progress", "how"]):
            return {
                "intent": "check_status", 
                "confidence": 0.7,
                "entities": {},
                "raw_input": user_input
            }
        elif any(word in user_input_lower for word in ["help", "explain", "what"]):
            return {
                "intent": "get_help",
                "confidence": 0.8,
                "entities": {},
                "raw_input": user_input
            }
        else:
            return {
                "intent": "general_query",
                "confidence": 0.5,
                "entities": {},
                "raw_input": user_input
            }
    
    def _extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract entities from text - simplified implementation"""
        entities = {}
        
        # Simple entity extraction
        if "urgent" in text.lower() or "priority" in text.lower():
            entities["priority"] = "high"
        if "later" in text.lower() or "whenever" in text.lower():
            entities["priority"] = "low"
            
        return entities
    
    async def get_pending_requests(self) -> List[Dict[str, Any]]:
        """Get all pending human requests"""
        return [req for req in self.pending_human_requests.values() 
                if req["status"] == "pending"]
    
    async def get_completed_requests(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get completed human requests"""
        completed = [req for req in self.pending_human_requests.values() 
                    if req["status"] == "completed"]
        return sorted(completed, key=lambda x: x["completed_at"], reverse=True)[:limit]
    
    async def simulate_human_response(self, request_id: str, response: Any) -> Dict[str, Any]:
        """Simulate human response for testing"""
        return await self._process_human_response({
            "request_id": request_id,
            "response": response
        })
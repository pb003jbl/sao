"""
Protocol Management System for Multi-Agent Workflow
"""
import json
from typing import Any, Dict, List, Optional, Callable
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum

class ProtocolType(str, Enum):
    HITL = "hitl_protocol"
    TASK_ACCEPTANCE = "task_acceptance_protocol" 
    WORKER_SELECTION = "worker_selection_protocol"

class ProtocolRule(BaseModel):
    """Individual protocol rule"""
    id: str
    condition: str  # Natural language condition
    action: str     # Action to take
    priority: int = 1
    active: bool = True

class Protocol(BaseModel):
    """Protocol definition"""
    id: str
    name: str
    type: ProtocolType
    description: str
    rules: List[ProtocolRule] = Field(default_factory=list)
    version: str = "1.0"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class ProtocolEngine:
    """Dynamic protocol loading and execution engine"""
    
    def __init__(self):
        self.protocols: Dict[str, Protocol] = {}
        self.protocol_handlers: Dict[ProtocolType, Callable] = {}
        self._load_default_protocols()
    
    def _load_default_protocols(self):
        """Load default protocols"""
        
        # HITL Protocol
        hitl_protocol = Protocol(
            id="default_hitl",
            name="Human-in-the-Loop Protocol",
            type=ProtocolType.HITL,
            description="Determines when human intervention is required",
            rules=[
                ProtocolRule(
                    id="complex_decision",
                    condition="task complexity > 8 OR uncertainty > 0.7",
                    action="require_human_input",
                    priority=1
                ),
                ProtocolRule(
                    id="user_explicit_request", 
                    condition="user explicitly requests human review",
                    action="require_human_input",
                    priority=1
                ),
                ProtocolRule(
                    id="error_threshold",
                    condition="error_count > 3 AND task_type == 'critical'",
                    action="require_human_input",
                    priority=2
                )
            ]
        )
        
        # Task Acceptance Protocol
        task_acceptance_protocol = Protocol(
            id="default_task_acceptance",
            name="Task Acceptance Protocol", 
            type=ProtocolType.TASK_ACCEPTANCE,
            description="Rules for accepting and validating tasks",
            rules=[
                ProtocolRule(
                    id="task_validation",
                    condition="task has required fields AND task.priority is defined",
                    action="accept_task",
                    priority=1
                ),
                ProtocolRule(
                    id="resource_check",
                    condition="required_resources are available AND worker_capacity > 0",
                    action="accept_task", 
                    priority=2
                ),
                ProtocolRule(
                    id="reject_invalid",
                    condition="task is incomplete OR resources unavailable",
                    action="reject_task",
                    priority=1
                )
            ]
        )
        
        # Worker Selection Protocol
        worker_selection_protocol = Protocol(
            id="default_worker_selection",
            name="Worker Selection Protocol",
            type=ProtocolType.WORKER_SELECTION,
            description="Rules for selecting appropriate worker agents",
            rules=[
                ProtocolRule(
                    id="skill_match",
                    condition="worker.skills contains required_skills",
                    action="select_worker",
                    priority=1
                ),
                ProtocolRule(
                    id="availability_check",
                    condition="worker.status == 'idle' AND worker.capacity > 0",
                    action="select_worker",
                    priority=2
                ),
                ProtocolRule(
                    id="load_balancing",
                    condition="multiple workers available",
                    action="select_least_loaded_worker",
                    priority=3
                )
            ]
        )
        
        self.protocols = {
            hitl_protocol.id: hitl_protocol,
            task_acceptance_protocol.id: task_acceptance_protocol,
            worker_selection_protocol.id: worker_selection_protocol
        }
    
    def register_protocol(self, protocol: Protocol):
        """Register a new protocol"""
        protocol.updated_at = datetime.utcnow()
        self.protocols[protocol.id] = protocol
    
    def get_protocol(self, protocol_id: str) -> Optional[Protocol]:
        """Get protocol by ID"""
        return self.protocols.get(protocol_id)
    
    def get_protocols_by_type(self, protocol_type: ProtocolType) -> List[Protocol]:
        """Get all protocols of a specific type"""
        return [p for p in self.protocols.values() if p.type == protocol_type]
    
    async def evaluate_protocol(self, protocol_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluate protocol rules against context"""
        protocol = self.get_protocol(protocol_id)
        if not protocol:
            return {"error": f"Protocol {protocol_id} not found"}
        
        results = []
        for rule in sorted(protocol.rules, key=lambda r: r.priority):
            if not rule.active:
                continue
                
            # Simple rule evaluation (in practice, you'd use a proper rule engine)
            result = await self._evaluate_rule(rule, context)
            results.append({
                "rule_id": rule.id,
                "condition": rule.condition,
                "action": rule.action,
                "result": result,
                "priority": rule.priority
            })
            
            # If rule matches and has high priority, return immediately
            if result and rule.priority == 1:
                return {
                    "protocol_id": protocol_id,
                    "matched_rule": rule.id,
                    "action": rule.action,
                    "all_results": results
                }
        
        return {
            "protocol_id": protocol_id,
            "matched_rule": None,
            "action": "no_action",
            "all_results": results
        }
    
    async def _evaluate_rule(self, rule: ProtocolRule, context: Dict[str, Any]) -> bool:
        """Evaluate individual rule - simplified implementation"""
        condition = rule.condition.lower()
        
        # Simple keyword-based evaluation (in practice, use proper rule engine)
        if "complexity" in condition and "context" in context:
            complexity = context.get("complexity", 0)
            if ">" in condition:
                threshold = float(condition.split(">")[1].strip().split()[0])
                return complexity > threshold
                
        if "error_count" in condition and "error_count" in context:
            error_count = context.get("error_count", 0)
            if ">" in condition:
                threshold = int(condition.split(">")[1].strip().split()[0])
                return error_count > threshold
                
        if "user explicitly requests" in condition:
            return context.get("user_request_human", False)
            
        if "required fields" in condition:
            required_fields = ["title", "description", "priority"]
            task = context.get("task", {})
            return all(field in task for field in required_fields)
            
        if "resources are available" in condition:
            return context.get("resources_available", False)
            
        if "worker.status == 'idle'" in condition:
            worker = context.get("worker", {})
            return worker.get("status") == "idle"
            
        # Default to False for unrecognized conditions
        return False
    
    def update_protocol(self, protocol_id: str, updates: Dict[str, Any]):
        """Update existing protocol"""
        if protocol_id in self.protocols:
            protocol = self.protocols[protocol_id]
            for key, value in updates.items():
                if hasattr(protocol, key):
                    setattr(protocol, key, value)
            protocol.updated_at = datetime.utcnow()
    
    def list_protocols(self) -> List[Dict[str, Any]]:
        """List all protocols"""
        return [
            {
                "id": p.id,
                "name": p.name,
                "type": p.type,
                "description": p.description,
                "rules_count": len(p.rules),
                "created_at": p.created_at.isoformat(),
                "updated_at": p.updated_at.isoformat()
            }
            for p in self.protocols.values()
        ]
"""
Base Agent Implementation for Multi-Agent System using Autogen Core
"""
import uuid
from typing import Any, Dict, List, Optional, Union
from datetime import datetime
from abc import ABC, abstractmethod
from pydantic import BaseModel, Field
from autogen_core import Agent, MessageContext
from autogen_core.models import UserMessage, AssistantMessage

class AgentConfig(BaseModel):
    """Configuration for all agents"""
    agent_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    agent_type: str
    name: str
    description: str
    protocols: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AgentMessage(BaseModel):
    """Standard message format between agents"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sender_id: str
    receiver_id: str
    message_type: str
    content: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    priority: str = "normal"  # high, normal, low

class AgentState(BaseModel):
    """Agent state tracking"""
    agent_id: str
    status: str = "idle"  # idle, busy, error, offline
    current_task: Optional[str] = None
    last_activity: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)

class BaseAgentImpl(Agent, ABC):
    """Base implementation for all agents in the system"""
    
    def __init__(self, config: AgentConfig):
        super().__init__(config.name)
        self.config = config
        self.state = AgentState(agent_id=config.agent_id)
        self.memory_events = []
        
    @abstractmethod
    async def handle_message(self, message: AgentMessage, ctx: MessageContext) -> Any:
        """Handle incoming messages from other agents"""
        pass
    
    async def send_message(self, receiver_id: str, message_type: str, 
                          content: Dict[str, Any], priority: str = "normal") -> AgentMessage:
        """Send message to another agent"""
        message = AgentMessage(
            sender_id=self.config.agent_id,
            receiver_id=receiver_id,
            message_type=message_type,
            content=content,
            priority=priority
        )
        
        # Log to agentic memory
        await self.log_to_memory("message_sent", {
            "message_id": message.id,
            "receiver": receiver_id,
            "type": message_type
        })
        
        return message
    
    async def update_state(self, status: str, current_task: Optional[str] = None, 
                          metadata: Optional[Dict[str, Any]] = None):
        """Update agent state"""
        self.state.status = status
        self.state.current_task = current_task
        self.state.last_activity = datetime.utcnow()
        if metadata:
            self.state.metadata.update(metadata)
            
        # Log state change to memory
        await self.log_to_memory("state_change", {
            "status": status,
            "task": current_task,
            "metadata": metadata
        })
    
    async def log_to_memory(self, event_type: str, data: Dict[str, Any]):
        """Log events to agentic memory"""
        event = {
            "id": str(uuid.uuid4()),
            "agent_id": self.config.agent_id,
            "agent_type": self.config.agent_type,
            "event_type": event_type,
            "data": data,
            "timestamp": datetime.utcnow().isoformat()
        }
        self.memory_events.append(event)
        # In a real implementation, this would be sent to the memory service
        
    def get_agent_info(self) -> Dict[str, Any]:
        """Get agent information"""
        return {
            "config": self.config.dict(),
            "state": self.state.dict(),
            "memory_events_count": len(self.memory_events)
        }
"""
Agentic Memory Service - Centralized event logging and trigger system
"""
import asyncio
from typing import Any, Dict, List, Optional, Callable
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
from motor.motor_asyncio import AsyncIOMotorDatabase
import json

class MemoryEvent(BaseModel):
    """Memory event structure"""
    id: str
    agent_id: str
    agent_type: str
    event_type: str
    data: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    processed: bool = False
    tags: List[str] = Field(default_factory=list)

class EventTrigger(BaseModel):
    """Event trigger configuration"""
    id: str
    name: str
    description: str
    event_pattern: Dict[str, Any]  # Pattern to match against events
    action: str  # Action to trigger
    target_agent: Optional[str] = None
    active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

class AgenticMemory:
    """Centralized memory service for all agents"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.events_collection = db["agentic_memory_events"]
        self.triggers_collection = db["memory_triggers"]
        self.event_listeners: List[Callable] = []
        self.triggers: Dict[str, EventTrigger] = {}
        self._setup_default_triggers()
    
    def _setup_default_triggers(self):
        """Setup default event triggers"""
        triggers = [
            EventTrigger(
                id="task_completion_trigger",
                name="Task Completion Trigger",
                description="Trigger when a task is completed",
                event_pattern={
                    "event_type": "task_completed",
                    "agent_type": "worker_agent"
                },
                action="notify_task_manager"
            ),
            EventTrigger(
                id="error_threshold_trigger", 
                name="Error Threshold Trigger",
                description="Trigger when error count exceeds threshold",
                event_pattern={
                    "event_type": "error_occurred",
                    "data.error_count": {"$gte": 3}
                },
                action="escalate_to_human"
            ),
            EventTrigger(
                id="worker_offline_trigger",
                name="Worker Offline Trigger", 
                description="Trigger when worker goes offline",
                event_pattern={
                    "event_type": "state_change",
                    "agent_type": "worker_agent",
                    "data.status": "offline"
                },
                action="redistribute_tasks"
            )
        ]
        
        for trigger in triggers:
            self.triggers[trigger.id] = trigger
    
    async def log_event(self, event: MemoryEvent) -> str:
        """Log event to memory"""
        event_dict = event.dict()
        event_dict["timestamp"] = event.timestamp.isoformat()
        
        # Store in MongoDB
        result = await self.events_collection.insert_one(event_dict)
        event_id = str(result.inserted_id)
        
        # Check triggers
        await self._check_triggers(event)
        
        # Notify listeners
        for listener in self.event_listeners:
            try:
                await listener(event)
            except Exception as e:
                print(f"Error in event listener: {e}")
        
        return event_id
    
    async def _check_triggers(self, event: MemoryEvent):
        """Check if event matches any triggers"""
        for trigger in self.triggers.values():
            if not trigger.active:
                continue
                
            if await self._match_pattern(event, trigger.event_pattern):
                await self._execute_trigger(trigger, event)
    
    async def _match_pattern(self, event: MemoryEvent, pattern: Dict[str, Any]) -> bool:
        """Check if event matches pattern"""
        event_dict = event.dict()
        
        for key, expected_value in pattern.items():
            # Handle nested keys like "data.error_count"
            if "." in key:
                keys = key.split(".")
                current = event_dict
                for k in keys:
                    if k in current:
                        current = current[k]
                    else:
                        return False
                actual_value = current
            else:
                actual_value = event_dict.get(key)
            
            # Handle different comparison operators
            if isinstance(expected_value, dict):
                if "$gte" in expected_value:
                    if not (isinstance(actual_value, (int, float)) and 
                           actual_value >= expected_value["$gte"]):
                        return False
                elif "$lt" in expected_value:
                    if not (isinstance(actual_value, (int, float)) and 
                           actual_value < expected_value["$lt"]):
                        return False
                elif "$in" in expected_value:
                    if actual_value not in expected_value["$in"]:
                        return False
            else:
                if actual_value != expected_value:
                    return False
        
        return True
    
    async def _execute_trigger(self, trigger: EventTrigger, event: MemoryEvent):
        """Execute trigger action"""
        print(f"Executing trigger: {trigger.name} for event: {event.id}")
        
        # In a real implementation, this would send messages to appropriate agents
        trigger_event = MemoryEvent(
            id=f"trigger_{trigger.id}_{event.id}",
            agent_id="memory_service",
            agent_type="memory_service",
            event_type="trigger_executed",
            data={
                "trigger_id": trigger.id,
                "trigger_action": trigger.action,
                "source_event_id": event.id,
                "target_agent": trigger.target_agent
            }
        )
        
        await self.log_event(trigger_event)
    
    async def get_events(self, agent_id: Optional[str] = None, 
                        event_type: Optional[str] = None,
                        limit: int = 100) -> List[MemoryEvent]:
        """Retrieve events from memory"""
        query = {}
        if agent_id:
            query["agent_id"] = agent_id
        if event_type:
            query["event_type"] = event_type
            
        cursor = self.events_collection.find(query).sort("timestamp", -1).limit(limit)
        events = []
        
        async for doc in cursor:
            doc["id"] = str(doc["_id"])
            del doc["_id"]
            doc["timestamp"] = datetime.fromisoformat(doc["timestamp"])
            events.append(MemoryEvent(**doc))
        
        return events
    
    async def get_agent_history(self, agent_id: str, hours: int = 24) -> List[MemoryEvent]:
        """Get agent history for specified hours"""
        since = datetime.utcnow() - timedelta(hours=hours)
        
        cursor = self.events_collection.find({
            "agent_id": agent_id,
            "timestamp": {"$gte": since.isoformat()}
        }).sort("timestamp", -1)
        
        events = []
        async for doc in cursor:
            doc["id"] = str(doc["_id"])
            del doc["_id"] 
            doc["timestamp"] = datetime.fromisoformat(doc["timestamp"])
            events.append(MemoryEvent(**doc))
        
        return events
    
    async def add_trigger(self, trigger: EventTrigger):
        """Add new event trigger"""
        self.triggers[trigger.id] = trigger
        await self.triggers_collection.insert_one(trigger.dict())
    
    async def remove_trigger(self, trigger_id: str):
        """Remove event trigger"""
        if trigger_id in self.triggers:
            del self.triggers[trigger_id]
            await self.triggers_collection.delete_one({"id": trigger_id})
    
    def add_event_listener(self, listener: Callable):
        """Add event listener"""
        self.event_listeners.append(listener)
    
    async def search_events(self, query: Dict[str, Any], limit: int = 100) -> List[MemoryEvent]:
        """Search events by custom query"""
        cursor = self.events_collection.find(query).sort("timestamp", -1).limit(limit)
        events = []
        
        async for doc in cursor:
            doc["id"] = str(doc["_id"])  
            del doc["_id"]
            doc["timestamp"] = datetime.fromisoformat(doc["timestamp"])
            events.append(MemoryEvent(**doc))
        
        return events
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get memory statistics"""
        total_events = await self.events_collection.count_documents({})
        
        # Events by type
        pipeline = [
            {"$group": {"_id": "$event_type", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        events_by_type = []
        async for doc in self.events_collection.aggregate(pipeline):
            events_by_type.append({"type": doc["_id"], "count": doc["count"]})
        
        # Events by agent type
        pipeline = [
            {"$group": {"_id": "$agent_type", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}}
        ]
        events_by_agent_type = []
        async for doc in self.events_collection.aggregate(pipeline):
            events_by_agent_type.append({"agent_type": doc["_id"], "count": doc["count"]})
        
        return {
            "total_events": total_events,
            "active_triggers": len([t for t in self.triggers.values() if t.active]),
            "total_triggers": len(self.triggers),
            "events_by_type": events_by_type,
            "events_by_agent_type": events_by_agent_type
        }
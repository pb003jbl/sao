"""
Multi-Agent Runtime System using Autogen Core
Orchestrates all agents and manages the workflow
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorDatabase

from autogen_core import AgentRuntime, MessageContext
from .base_agent import AgentMessage
from .memory_service import MemoryEvent
from .protocols import ProtocolEngine
from .memory_service import AgenticMemory
from .hitl_agent import HITLAgent
from .orchestrator_agent import OrchestratorAgent
from .task_manager_agent import TaskManagerAgent
from .worker_agent import WorkerAgent, MCPTool

logger = logging.getLogger(__name__)

class MultiAgentRuntime:
    """
    Multi-Agent Runtime System
    Manages all agents and coordinates their interactions
    """
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        
        # Initialize core services
        self.protocol_engine = ProtocolEngine()
        self.agentic_memory = AgenticMemory(db)
        
        # Initialize agents
        self.agents = {}
        self.hitl_agent = None
        self.orchestrator_agent = None
        self.task_manager_agent = None
        self.worker_agents = {}
        
        # Runtime state
        self.active_workflows = {}
        self.system_status = "initializing"
        
        # Setup runtime
        self._setup_agents()
        self._setup_event_listeners()
        
    def _setup_agents(self):
        """Initialize all agents"""
        
        # HITL Agent
        self.hitl_agent = HITLAgent(self.protocol_engine)
        self.agents[self.hitl_agent.config.agent_id] = self.hitl_agent
        
        # Orchestrator Agent
        self.orchestrator_agent = OrchestratorAgent(self.protocol_engine)
        self.agents[self.orchestrator_agent.config.agent_id] = self.orchestrator_agent
        
        # Task Manager Agent
        self.task_manager_agent = TaskManagerAgent(self.protocol_engine)
        self.agents[self.task_manager_agent.config.agent_id] = self.task_manager_agent
        
        # Create initial worker agents
        self._create_default_workers()
        
        logger.info(f"Initialized {len(self.agents)} agents")
    
    def _create_default_workers(self):
        """Create default worker agents with different specializations"""
        
        worker_configs = [
            {
                "id": "text_worker_1",
                "name": "Text Processing Worker",
                "description": "Specialized in text processing and analysis",
                "skills": ["text_processing", "writing", "summarization", "analysis"],
                "max_capacity": 3
            },
            {
                "id": "data_worker_1", 
                "name": "Data Analysis Worker",
                "description": "Specialized in data analysis and statistics",
                "skills": ["data_analysis", "statistics", "visualization"],
                "max_capacity": 2
            },
            {
                "id": "research_worker_1",
                "name": "Research Worker",
                "description": "Specialized in research and information gathering",
                "skills": ["research", "web_search", "information_gathering"],
                "max_capacity": 4
            },
            {
                "id": "general_worker_1",
                "name": "General Purpose Worker",
                "description": "General purpose worker for various tasks",
                "skills": ["general", "file_processing", "calculation"],
                "max_capacity": 5
            }
        ]
        
        for config in worker_configs:
            worker = WorkerAgent(config)
            self.worker_agents[worker.config.agent_id] = worker
            self.agents[worker.config.agent_id] = worker
            
            # Register worker with task manager
            asyncio.create_task(self._register_worker_with_task_manager(worker))
    
    async def _register_worker_with_task_manager(self, worker: WorkerAgent):
        """Register worker with task manager"""
        try:
            status = await worker._get_status()
            await self.task_manager_agent._register_worker({
                "worker_info": {
                    "id": worker.config.agent_id,
                    "name": worker.config.name,
                    "skills": worker.skills,
                    "max_capacity": worker.max_capacity,
                    "status": "idle"
                }
            })
        except Exception as e:
            logger.error(f"Error registering worker {worker.config.agent_id}: {e}")
    
    def _setup_event_listeners(self):
        """Setup event listeners for agentic memory"""
        
        async def memory_event_listener(event: MemoryEvent):
            """Listen to memory events and notify relevant agents"""
            try:
                # Forward memory events to orchestrator for processing
                if event.agent_type != "orchestrator_agent":
                    message = AgentMessage(
                        sender_id="memory_service",
                        receiver_id=self.orchestrator_agent.config.agent_id,
                        message_type="memory_event",
                        content={"event": event.dict()}
                    )
                    
                    ctx = MessageContext()  # Simplified context
                    await self.orchestrator_agent.handle_message(message, ctx)
                    
            except Exception as e:
                logger.error(f"Error in memory event listener: {e}")
        
        self.agentic_memory.add_event_listener(memory_event_listener)
    
    async def start(self):
        """Start the multi-agent runtime"""
        logger.info("Starting Multi-Agent Runtime System...")
        
        # Log system startup
        startup_event = MemoryEvent(
            id="system_startup",
            agent_id="runtime_system",
            agent_type="runtime_system", 
            event_type="system_started",
            data={
                "total_agents": len(self.agents),
                "worker_count": len(self.worker_agents),
                "startup_time": datetime.utcnow().isoformat()
            }
        )
        
        await self.agentic_memory.log_event(startup_event)
        
        self.system_status = "running"
        logger.info("Multi-Agent Runtime System started successfully")
    
    async def stop(self):
        """Stop the multi-agent runtime"""
        logger.info("Stopping Multi-Agent Runtime System...")
        
        # Log system shutdown
        shutdown_event = MemoryEvent(
            id="system_shutdown",
            agent_id="runtime_system",
            agent_type="runtime_system",
            event_type="system_stopped", 
            data={
                "shutdown_time": datetime.utcnow().isoformat(),
                "active_workflows": len(self.active_workflows)
            }
        )
        
        await self.agentic_memory.log_event(shutdown_event)
        
        self.system_status = "stopped"
        logger.info("Multi-Agent Runtime System stopped")
    
    async def process_user_request(self, user_input: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Process user request through the multi-agent workflow"""
        try:
            request_id = f"req_{datetime.utcnow().timestamp()}"
            
            # Step 1: Parse human intent (HITL Agent)
            intent_message = AgentMessage(
                sender_id="user",
                receiver_id=self.hitl_agent.config.agent_id,
                message_type="get_human_intent",
                content={
                    "user_input": user_input,
                    "context": context or {}
                }
            )
            
            intent_result = await self.hitl_agent.handle_message(intent_message, MessageContext())
            
            # Step 2: Check if HITL is needed
            hitl_check_message = AgentMessage(
                sender_id="user",
                receiver_id=self.hitl_agent.config.agent_id,
                message_type="evaluate_hitl_need",
                content={
                    "task": {"user_input": user_input},
                    "complexity": self._estimate_complexity(user_input),
                    "uncertainty": 0.3,  # Default uncertainty
                    "user_request_human": "human" in user_input.lower()
                }
            )
            
            hitl_decision = await self.hitl_agent.handle_message(hitl_check_message, MessageContext())
            
            # Step 3: If HITL required, handle human interaction
            if hitl_decision.get("requires_human", False):
                human_request = await self.hitl_agent._request_human_input({
                    "request_id": request_id,
                    "question": f"Please review this request: {user_input}",
                    "context": context or {},
                    "urgency": "normal"
                })
                
                return {
                    "status": "pending_human_input",
                    "request_id": request_id,
                    "hitl_decision": hitl_decision,
                    "message": "Human input required - request has been queued"
                }
            
            # Step 4: Process through orchestrator
            orchestrator_message = AgentMessage(
                sender_id="user",
                receiver_id=self.orchestrator_agent.config.agent_id,
                message_type="process_user_intent",
                content={
                    "intent": intent_result,
                    "context": context or {}
                }
            )
            
            workflow_result = await self.orchestrator_agent.handle_message(orchestrator_message, MessageContext())
            workflow_id = workflow_result.get("workflow_id")
            
            if not workflow_id:
                return {
                    "status": "error",
                    "message": "Failed to create workflow",
                    "details": workflow_result
                }
            
            # Step 5: Assign tasks through task manager
            tasks = workflow_result.get("tasks", [])
            assignment_results = []
            
            for task in tasks:
                assignment_message = AgentMessage(
                    sender_id=self.orchestrator_agent.config.agent_id,
                    receiver_id=self.task_manager_agent.config.agent_id,
                    message_type="assign_task",
                    content={
                        "task": task,
                        "workflow_id": workflow_id
                    }
                )
                
                assignment_result = await self.task_manager_agent.handle_message(assignment_message, MessageContext())
                assignment_results.append(assignment_result)
                
                # If task assigned successfully, execute on worker
                if assignment_result.get("status") == "assigned":
                    worker_id = assignment_result.get("worker_id")
                    assignment_id = assignment_result.get("assignment_id")
                    
                    if worker_id in self.worker_agents:
                        # Execute task on worker (async)
                        asyncio.create_task(self._execute_task_on_worker(
                            worker_id, task, assignment_id, workflow_id
                        ))
            
            # Store workflow
            self.active_workflows[workflow_id] = {
                "id": workflow_id,
                "user_input": user_input,
                "intent": intent_result,
                "tasks": tasks,
                "assignments": assignment_results,
                "status": "in_progress",
                "created_at": datetime.utcnow().isoformat()
            }
            
            return {
                "status": "processing",
                "workflow_id": workflow_id,
                "intent": intent_result,
                "hitl_decision": hitl_decision,
                "tasks_created": len(tasks),
                "tasks_assigned": len([r for r in assignment_results if r.get("status") == "assigned"]),
                "tasks_queued": len([r for r in assignment_results if r.get("status") == "queued"]),
                "message": f"Created workflow with {len(tasks)} tasks"
            }
            
        except Exception as e:
            logger.error(f"Error processing user request: {e}")
            return {
                "status": "error",
                "message": str(e),
                "request_id": request_id
            }
    
    async def _execute_task_on_worker(self, worker_id: str, task: Dict[str, Any], 
                                    assignment_id: str, workflow_id: str):
        """Execute task on worker agent"""
        try:
            worker = self.worker_agents[worker_id]
            
            execution_message = AgentMessage(
                sender_id=self.task_manager_agent.config.agent_id,
                receiver_id=worker_id,
                message_type="execute_task",
                content={
                    "task": task,
                    "assignment_id": assignment_id,
                    "workflow_id": workflow_id
                }
            )
            
            execution_result = await worker.handle_message(execution_message, MessageContext())
            
            # Report back to task manager
            completion_message = AgentMessage(
                sender_id=worker_id,
                receiver_id=self.task_manager_agent.config.agent_id,
                message_type="task_completion",
                content={
                    "assignment_id": assignment_id,
                    "result": execution_result,
                    "success": execution_result.get("status") == "completed"
                }
            )
            
            await self.task_manager_agent.handle_message(completion_message, MessageContext())
            
        except Exception as e:
            logger.error(f"Error executing task on worker {worker_id}: {e}")
    
    def _estimate_complexity(self, user_input: str) -> int:
        """Estimate task complexity (1-10 scale)"""
        complexity = 5  # Default
        
        # Simple heuristics
        if len(user_input.split()) > 50:
            complexity += 2
        if any(word in user_input.lower() for word in ["complex", "detailed", "comprehensive"]):
            complexity += 2
        if any(word in user_input.lower() for word in ["simple", "quick", "basic"]):
            complexity -= 2
        if any(word in user_input.lower() for word in ["analyze", "research", "investigate"]):
            complexity += 1
            
        return max(1, min(10, complexity))
    
    async def get_workflow_status(self, workflow_id: str) -> Dict[str, Any]:
        """Get status of a specific workflow"""
        if workflow_id not in self.active_workflows:
            return {"error": f"Workflow {workflow_id} not found"}
        
        workflow = self.active_workflows[workflow_id]
        
        # Get updated status from orchestrator
        status_message = AgentMessage(
            sender_id="runtime_system",
            receiver_id=self.orchestrator_agent.config.agent_id,
            message_type="get_workflow_status",
            content={"workflow_id": workflow_id}
        )
        
        orchestrator_status = await self.orchestrator_agent.handle_message(status_message, MessageContext())
        
        return {
            "workflow": workflow,
            "orchestrator_status": orchestrator_status,
            "system_status": self.system_status
        }
    
    async def get_system_status(self) -> Dict[str, Any]:
        """Get overall system status"""
        
        # Get memory statistics
        memory_stats = await self.agentic_memory.get_statistics()
        
        # Get worker pool status
        pool_status = await self.task_manager_agent._get_worker_pool_status()
        
        # Get orchestrator statistics  
        orchestrator_stats = await self.orchestrator_agent.get_workflow_statistics()
        
        return {
            "system_status": self.system_status,
            "total_agents": len(self.agents),
            "active_workflows": len(self.active_workflows),
            "memory_statistics": memory_stats,
            "worker_pool": pool_status,
            "orchestrator_stats": orchestrator_stats,
            "protocols": self.protocol_engine.list_protocols()
        }
    
    async def add_worker(self, worker_config: Dict[str, Any]) -> Dict[str, Any]:
        """Add new worker to the system"""
        try:
            worker = WorkerAgent(worker_config)
            self.worker_agents[worker.config.agent_id] = worker
            self.agents[worker.config.agent_id] = worker
            
            # Register with task manager
            await self._register_worker_with_task_manager(worker)
            
            # Log event
            await self.agentic_memory.log_event(MemoryEvent(
                id=f"worker_added_{worker.config.agent_id}",
                agent_id="runtime_system",
                agent_type="runtime_system",
                event_type="worker_added",
                data={
                    "worker_id": worker.config.agent_id,
                    "worker_name": worker.config.name,
                    "skills": worker.skills
                }
            ))
            
            return {
                "status": "added",
                "worker_id": worker.config.agent_id,
                "total_workers": len(self.worker_agents)
            }
            
        except Exception as e:
            logger.error(f"Error adding worker: {e}")
            return {"status": "error", "message": str(e)}
    
    async def remove_worker(self, worker_id: str) -> Dict[str, Any]:
        """Remove worker from the system"""
        try:
            if worker_id not in self.worker_agents:
                return {"error": f"Worker {worker_id} not found"}
            
            # Redistribute tasks from this worker
            await self.task_manager_agent._redistribute_tasks({"worker_id": worker_id})
            
            # Remove worker
            del self.worker_agents[worker_id]
            del self.agents[worker_id]
            
            # Log event
            await self.agentic_memory.log_event(MemoryEvent(
                id=f"worker_removed_{worker_id}",
                agent_id="runtime_system",
                agent_type="runtime_system",
                event_type="worker_removed",
                data={"worker_id": worker_id}
            ))
            
            return {
                "status": "removed",
                "worker_id": worker_id,
                "total_workers": len(self.worker_agents)
            }
            
        except Exception as e:
            logger.error(f"Error removing worker: {e}")
            return {"status": "error", "message": str(e)}
    
    async def update_protocol(self, protocol_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update protocol configuration"""
        try:
            self.protocol_engine.update_protocol(protocol_id, updates)
            
            # Log event
            await self.agentic_memory.log_event(MemoryEvent(
                id=f"protocol_updated_{protocol_id}",
                agent_id="runtime_system",
                agent_type="runtime_system",
                event_type="protocol_updated",
                data={
                    "protocol_id": protocol_id,
                    "updates": list(updates.keys())
                }
            ))
            
            return {"status": "updated", "protocol_id": protocol_id}
            
        except Exception as e:
            logger.error(f"Error updating protocol: {e}")
            return {"status": "error", "message": str(e)}
    
    async def simulate_human_response(self, request_id: str, response: Any) -> Dict[str, Any]:
        """Simulate human response (for testing)"""
        return await self.hitl_agent.simulate_human_response(request_id, response)

# Global runtime instance
_runtime_instance = None

async def get_runtime(db: AsyncIOMotorDatabase) -> MultiAgentRuntime:
    """Get or create runtime instance"""
    global _runtime_instance
    
    if _runtime_instance is None:
        _runtime_instance = MultiAgentRuntime(db)
        await _runtime_instance.start()
    
    return _runtime_instance
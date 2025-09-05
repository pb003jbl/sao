"""
Orchestrator Agent Implementation
Breaks down user intent into serialized tasks and orchestrates the workflow
"""
from typing import Any, Dict, List, Optional
from datetime import datetime
import uuid
from autogen_core import MessageContext
from .base_agent import BaseAgentImpl, AgentConfig, AgentMessage
from .protocols import ProtocolEngine

class Task(dict):
    """Task representation"""
    def __init__(self, title: str, description: str, priority: str = "normal", **kwargs):
        task_id = str(uuid.uuid4())
        super().__init__({
            "id": task_id,
            "title": title,
            "description": description,
            "priority": priority,
            "status": "created",
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "dependencies": kwargs.get("dependencies", []),
            "required_skills": kwargs.get("required_skills", []),
            "estimated_duration": kwargs.get("estimated_duration", 0),
            "complexity": kwargs.get("complexity", 5),
            "metadata": kwargs.get("metadata", {}),
            **{k: v for k, v in kwargs.items() if k not in ["dependencies", "required_skills", "estimated_duration", "complexity", "metadata"]}
        })

class OrchestratorAgent(BaseAgentImpl):
    """
    Orchestrator Agent
    - Breaks down user intent into serialized tasks
    - Orchestrates task execution workflow
    - Logs events in Agentic Memory
    - Listens to events from memory service
    """
    
    def __init__(self, protocol_engine: ProtocolEngine):
        config = AgentConfig(
            agent_type="orchestrator_agent",
            name="Orchestrator Agent", 
            description="Task breakdown and workflow orchestration agent",
            protocols=["task_acceptance_protocol"]
        )
        super().__init__(config)
        self.protocol_engine = protocol_engine
        self.active_workflows = {}
        self.task_queue = []
        self.completed_tasks = []
        
    async def handle_message(self, message: AgentMessage, ctx: MessageContext) -> Any:
        """Handle incoming messages"""
        await self.log_to_memory("message_received", {
            "from": message.sender_id,
            "type": message.message_type,
            "content_keys": list(message.content.keys())
        })
        
        if message.message_type == "process_user_intent":
            return await self._process_user_intent(message.content)
        elif message.message_type == "create_workflow":
            return await self._create_workflow(message.content)
        elif message.message_type == "update_task_status":
            return await self._update_task_status(message.content)
        elif message.message_type == "get_workflow_status":
            return await self._get_workflow_status(message.content)
        elif message.message_type == "memory_event":
            return await self._handle_memory_event(message.content)
        else:
            return {"error": f"Unknown message type: {message.message_type}"}
    
    async def _process_user_intent(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Process user intent and break down into tasks"""
        await self.update_state("processing", "user_intent_analysis")
        
        user_intent = content.get("intent", {})
        context = content.get("context", {})
        
        # Break down intent into tasks
        tasks = await self._break_down_intent(user_intent, context)
        
        # Create workflow
        workflow_id = str(uuid.uuid4())
        workflow = {
            "id": workflow_id,
            "user_intent": user_intent,
            "tasks": tasks,
            "status": "created",
            "created_at": datetime.utcnow().isoformat(),
            "progress": 0,
            "total_tasks": len(tasks)
        }
        
        self.active_workflows[workflow_id] = workflow
        
        await self.log_to_memory("workflow_created", {
            "workflow_id": workflow_id,
            "task_count": len(tasks),
            "intent": user_intent.get("intent", "unknown")
        })
        
        await self.update_state("idle")
        
        return {
            "workflow_id": workflow_id,
            "tasks": tasks,
            "status": "created",
            "message": f"Created workflow with {len(tasks)} tasks"
        }
    
    async def _break_down_intent(self, user_intent: Dict[str, Any], context: Dict[str, Any]) -> List[Task]:
        """Break down user intent into executable tasks"""
        intent_type = user_intent.get("intent", "general_query")
        raw_input = user_intent.get("raw_input", "")
        entities = user_intent.get("entities", {})
        
        tasks = []
        
        if intent_type == "create_task":
            # Extract task details from intent
            priority = entities.get("priority", "normal")
            
            # Simple task creation based on keywords
            if "report" in raw_input.lower():
                tasks.extend([
                    Task(
                        title="Gather Data",
                        description="Collect and organize data for the report",
                        priority=priority,
                        required_skills=["data_analysis"],
                        complexity=6,
                        estimated_duration=30
                    ),
                    Task(
                        title="Analyze Data", 
                        description="Perform analysis on collected data",
                        priority=priority,
                        required_skills=["data_analysis", "statistics"],
                        complexity=7,
                        estimated_duration=45,
                        dependencies=[tasks[0]["id"] if tasks else None]
                    ),
                    Task(
                        title="Generate Report",
                        description="Create final report document",
                        priority=priority,
                        required_skills=["writing", "formatting"],
                        complexity=5,
                        estimated_duration=20,
                        dependencies=[tasks[1]["id"] if len(tasks) > 1 else None]
                    )
                ])
                
            elif "analysis" in raw_input.lower():
                tasks.append(Task(
                    title="Perform Analysis",
                    description=f"Analyze: {raw_input}",
                    priority=priority,
                    required_skills=["analysis"],
                    complexity=7,
                    estimated_duration=60
                ))
                
            elif "research" in raw_input.lower():
                tasks.extend([
                    Task(
                        title="Research Topic",
                        description=f"Research information about: {raw_input}",
                        priority=priority,
                        required_skills=["research", "web_search"],
                        complexity=6,
                        estimated_duration=45
                    ),
                    Task(
                        title="Summarize Findings",
                        description="Summarize research findings",
                        priority=priority,
                        required_skills=["writing", "summarization"],
                        complexity=5,
                        estimated_duration=15,
                        dependencies=[tasks[0]["id"] if tasks else None]
                    )
                ])
            else:
                # Generic task
                tasks.append(Task(
                    title="Process Request",
                    description=raw_input,
                    priority=priority,
                    complexity=5,
                    estimated_duration=30
                ))
                
        elif intent_type == "check_status":
            tasks.append(Task(
                title="Status Check",
                description="Check system and workflow status",
                priority="high",
                required_skills=["monitoring"],
                complexity=3,
                estimated_duration=5
            ))
            
        elif intent_type == "get_help":
            tasks.append(Task(
                title="Provide Help",
                description="Provide help information to user",
                priority="normal",
                required_skills=["knowledge_base"],
                complexity=4,
                estimated_duration=10
            ))
            
        else:
            # Default task for unknown intents
            tasks.append(Task(
                title="Process Query",
                description=raw_input,
                priority="normal",
                complexity=5,
                estimated_duration=20
            ))
        
        return tasks
    
    async def _create_workflow(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Create workflow from provided tasks"""
        tasks = content.get("tasks", [])
        workflow_name = content.get("name", "Custom Workflow")
        
        workflow_id = str(uuid.uuid4())
        workflow = {
            "id": workflow_id,
            "name": workflow_name,
            "tasks": tasks,
            "status": "created",
            "created_at": datetime.utcnow().isoformat(),
            "progress": 0,
            "total_tasks": len(tasks)
        }
        
        self.active_workflows[workflow_id] = workflow
        
        await self.log_to_memory("custom_workflow_created", {
            "workflow_id": workflow_id,
            "name": workflow_name,
            "task_count": len(tasks)
        })
        
        return {"workflow_id": workflow_id, "status": "created"}
    
    async def _update_task_status(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Update task status within workflow"""
        workflow_id = content.get("workflow_id")
        task_id = content.get("task_id")
        new_status = content.get("status")
        result = content.get("result")
        
        if workflow_id not in self.active_workflows:
            return {"error": f"Workflow {workflow_id} not found"}
        
        workflow = self.active_workflows[workflow_id]
        
        # Find and update task
        task_updated = False
        for task in workflow["tasks"]:
            if task["id"] == task_id:
                task["status"] = new_status
                task["updated_at"] = datetime.utcnow().isoformat()
                if result:
                    task["result"] = result
                task_updated = True
                break
        
        if not task_updated:
            return {"error": f"Task {task_id} not found in workflow {workflow_id}"}
        
        # Update workflow progress
        completed_tasks = sum(1 for task in workflow["tasks"] if task["status"] == "completed")
        workflow["progress"] = (completed_tasks / workflow["total_tasks"]) * 100
        
        # Check if workflow is complete
        if completed_tasks == workflow["total_tasks"]:
            workflow["status"] = "completed"
            workflow["completed_at"] = datetime.utcnow().isoformat()
            
            await self.log_to_memory("workflow_completed", {
                "workflow_id": workflow_id,
                "total_tasks": workflow["total_tasks"],
                "duration": "calculated_duration_here"
            })
        
        await self.log_to_memory("task_status_updated", {
            "workflow_id": workflow_id,
            "task_id": task_id,
            "new_status": new_status,
            "workflow_progress": workflow["progress"]
        })
        
        return {
            "workflow_id": workflow_id,
            "task_id": task_id, 
            "status": new_status,
            "workflow_progress": workflow["progress"]
        }
    
    async def _get_workflow_status(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Get workflow status"""
        workflow_id = content.get("workflow_id")
        
        if workflow_id not in self.active_workflows:
            return {"error": f"Workflow {workflow_id} not found"}
        
        workflow = self.active_workflows[workflow_id]
        
        return {
            "workflow_id": workflow_id,
            "status": workflow["status"],
            "progress": workflow["progress"],
            "tasks": workflow["tasks"],
            "created_at": workflow["created_at"]
        }
    
    async def _handle_memory_event(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Handle events from memory service"""
        event = content.get("event", {})
        event_type = event.get("event_type")
        
        if event_type == "trigger_executed":
            trigger_action = event.get("data", {}).get("trigger_action")
            
            if trigger_action == "redistribute_tasks":
                await self._handle_task_redistribution(event)
            elif trigger_action == "escalate_to_human":
                await self._handle_human_escalation(event)
                
        return {"status": "processed"}
    
    async def _handle_task_redistribution(self, event: Dict[str, Any]):
        """Handle task redistribution when worker goes offline"""
        await self.log_to_memory("task_redistribution_triggered", {
            "trigger_event": event.get("id"),
            "reason": "worker_offline"
        })
        
        # In practice, would reassign tasks from offline worker to available workers
        print("[Orchestrator] Task redistribution triggered")
    
    async def _handle_human_escalation(self, event: Dict[str, Any]):
        """Handle escalation to human"""
        await self.log_to_memory("human_escalation_triggered", {
            "trigger_event": event.get("id"),
            "reason": "error_threshold_exceeded"
        })
        
        # In practice, would notify HITL agent
        print("[Orchestrator] Human escalation triggered")
    
    async def get_active_workflows(self) -> List[Dict[str, Any]]:
        """Get all active workflows"""
        return list(self.active_workflows.values())
    
    async def get_workflow_statistics(self) -> Dict[str, Any]:
        """Get workflow statistics"""
        total_workflows = len(self.active_workflows)
        completed_workflows = sum(1 for w in self.active_workflows.values() 
                                 if w["status"] == "completed")
        
        return {
            "total_workflows": total_workflows,
            "completed_workflows": completed_workflows,
            "active_workflows": total_workflows - completed_workflows,
            "completion_rate": (completed_workflows / total_workflows * 100) if total_workflows > 0 else 0
        }
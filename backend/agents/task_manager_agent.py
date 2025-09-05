"""
Task Manager Agent Implementation
Manages task assignment, worker selection, and task completion validation
"""
from typing import Any, Dict, List, Optional
from datetime import datetime
import asyncio
import uuid
from autogen_core import MessageContext
from .base_agent import BaseAgentImpl, AgentConfig, AgentMessage
from .protocols import ProtocolEngine, ProtocolType

class TaskAssignment(dict):
    """Task assignment representation"""
    def __init__(self, task_id: str, worker_id: str, assigned_by: str, **kwargs):
        assignment_id = str(uuid.uuid4())
        super().__init__({
            "id": assignment_id,
            "task_id": task_id,
            "worker_id": worker_id,
            "assigned_by": assigned_by,
            "status": "assigned",
            "assigned_at": datetime.utcnow().isoformat(),
            "priority": kwargs.get("priority", "normal"),
            "deadline": kwargs.get("deadline"),
            "metadata": kwargs.get("metadata", {}),
            **{k: v for k, v in kwargs.items() if k not in ["priority", "deadline", "metadata"]}
        })

class TaskManagerAgent(BaseAgentImpl):
    """
    Task Manager Agent
    - Assigns tasks to worker agents
    - Checks Task Acceptance Protocol (TAP)
    - Approves task completion
    - Gives feedback to Orchestrator on tasks success or failure
    - Logs in Agentic Memory
    """
    
    def __init__(self, protocol_engine: ProtocolEngine):
        config = AgentConfig(
            agent_type="task_manager_agent",
            name="Task Manager Agent",
            description="Task assignment and worker management agent",
            protocols=["task_acceptance_protocol", "worker_selection_protocol"]
        )
        super().__init__(config)
        self.protocol_engine = protocol_engine
        self.worker_pool = {}  # worker_id -> worker_info
        self.task_assignments = {}  # assignment_id -> TaskAssignment
        self.task_queue = []
        self.completed_tasks = []
        
    async def handle_message(self, message: AgentMessage, ctx: MessageContext) -> Any:
        """Handle incoming messages"""
        await self.log_to_memory("message_received", {
            "from": message.sender_id,
            "type": message.message_type,
            "content_keys": list(message.content.keys())
        })
        
        if message.message_type == "assign_task":
            return await self._assign_task(message.content)
        elif message.message_type == "register_worker":
            return await self._register_worker(message.content)
        elif message.message_type == "worker_status_update":
            return await self._update_worker_status(message.content)
        elif message.message_type == "task_completion":
            return await self._handle_task_completion(message.content)
        elif message.message_type == "get_worker_pool":
            return await self._get_worker_pool_status()
        elif message.message_type == "redistribute_tasks":
            return await self._redistribute_tasks(message.content)
        else:
            return {"error": f"Unknown message type: {message.message_type}"}
    
    async def _assign_task(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Assign task to appropriate worker"""
        await self.update_state("assigning_task", f"task_{content.get('task', {}).get('id', 'unknown')}")
        
        task = content.get("task", {})
        workflow_id = content.get("workflow_id")
        
        # Check Task Acceptance Protocol
        acceptance_result = await self._check_task_acceptance(task)
        if not acceptance_result["accepted"]:
            await self.log_to_memory("task_rejected", {
                "task_id": task.get("id"),
                "reason": acceptance_result["reason"]
            })
            return {
                "status": "rejected",
                "reason": acceptance_result["reason"],
                "task_id": task.get("id")
            }
        
        # Select appropriate worker
        worker_selection = await self._select_worker(task)
        if not worker_selection["worker_found"]:
            # Add to queue if no worker available
            self.task_queue.append({
                "task": task,
                "workflow_id": workflow_id,
                "queued_at": datetime.utcnow().isoformat()
            })
            
            await self.log_to_memory("task_queued", {
                "task_id": task.get("id"),
                "reason": "no_available_worker",
                "queue_size": len(self.task_queue)
            })
            
            return {
                "status": "queued",
                "reason": "No available worker",
                "task_id": task.get("id"),
                "queue_position": len(self.task_queue)
            }
        
        # Create assignment
        worker_id = worker_selection["worker_id"]
        assignment = TaskAssignment(
            task_id=task["id"],
            worker_id=worker_id,
            assigned_by=self.config.agent_id,
            workflow_id=workflow_id,
            priority=task.get("priority", "normal")
        )
        
        self.task_assignments[assignment["id"]] = assignment
        
        # Update worker status
        if worker_id in self.worker_pool:
            self.worker_pool[worker_id]["status"] = "busy"
            self.worker_pool[worker_id]["current_task"] = task["id"]
            self.worker_pool[worker_id]["last_assigned"] = datetime.utcnow().isoformat()
        
        await self.log_to_memory("task_assigned", {
            "assignment_id": assignment["id"],
            "task_id": task["id"],
            "worker_id": worker_id,
            "workflow_id": workflow_id
        })
        
        await self.update_state("idle")
        
        return {
            "status": "assigned", 
            "assignment_id": assignment["id"],
            "worker_id": worker_id,
            "task_id": task["id"]
        }
    
    async def _check_task_acceptance(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """Check if task meets acceptance criteria"""
        context = {
            "task": task,
            "required_resources": task.get("required_skills", []),
            "resources_available": len(self.worker_pool) > 0,
            "worker_capacity": sum(1 for w in self.worker_pool.values() if w["status"] == "idle")
        }
        
        protocol_result = await self.protocol_engine.evaluate_protocol(
            "default_task_acceptance", context
        )
        
        accepted = protocol_result.get("action") == "accept_task"
        reason = f"Protocol: {protocol_result.get('matched_rule', 'no_match')}"
        
        return {
            "accepted": accepted,
            "reason": reason,
            "protocol_result": protocol_result
        }
    
    async def _select_worker(self, task: Dict[str, Any]) -> Dict[str, Any]:
        """Select appropriate worker using Worker Selection Protocol"""
        required_skills = task.get("required_skills", [])
        task_priority = task.get("priority", "normal")
        
        # Get available workers
        available_workers = [
            worker for worker in self.worker_pool.values()
            if worker["status"] == "idle"
        ]
        
        if not available_workers:
            return {"worker_found": False, "reason": "no_idle_workers"}
        
        # Evaluate each worker
        best_worker = None
        best_score = -1
        
        for worker in available_workers:
            context = {
                "worker": worker,
                "required_skills": required_skills,
                "task_priority": task_priority
            }
            
            protocol_result = await self.protocol_engine.evaluate_protocol(
                "default_worker_selection", context
            )
            
            if protocol_result.get("action") in ["select_worker", "select_least_loaded_worker"]:
                # Calculate worker score
                score = await self._calculate_worker_score(worker, task)
                if score > best_score:
                    best_score = score
                    best_worker = worker
        
        if best_worker:
            return {
                "worker_found": True,
                "worker_id": best_worker["id"],
                "worker": best_worker,
                "score": best_score
            }
        else:
            return {"worker_found": False, "reason": "no_suitable_worker"}
    
    async def _calculate_worker_score(self, worker: Dict[str, Any], task: Dict[str, Any]) -> float:
        """Calculate worker suitability score for task"""
        score = 0.0
        
        # Skill matching
        worker_skills = set(worker.get("skills", []))
        required_skills = set(task.get("required_skills", []))
        
        if required_skills:
            skill_match_ratio = len(worker_skills.intersection(required_skills)) / len(required_skills)
            score += skill_match_ratio * 40  # 40% weight for skill match
        else:
            score += 40  # No specific skills required
        
        # Availability (idle status already checked)
        score += 20
        
        # Load balancing (fewer current tasks is better)
        current_load = worker.get("current_load", 0)
        max_load = worker.get("max_capacity", 5)
        load_score = max(0, (max_load - current_load) / max_load) * 20
        score += load_score
        
        # Performance history
        success_rate = worker.get("success_rate", 0.8)
        score += success_rate * 20
        
        return score
    
    async def _register_worker(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Register new worker in the pool"""
        worker_info = content.get("worker_info", {})
        worker_id = worker_info.get("id", str(uuid.uuid4()))
        
        worker_data = {
            "id": worker_id,
            "name": worker_info.get("name", f"Worker-{worker_id[:8]}"),
            "skills": worker_info.get("skills", []),
            "status": "idle",
            "max_capacity": worker_info.get("max_capacity", 3),
            "current_load": 0,
            "current_task": None,
            "success_rate": worker_info.get("success_rate", 1.0),
            "registered_at": datetime.utcnow().isoformat(),
            "last_activity": datetime.utcnow().isoformat(),
            "metadata": worker_info.get("metadata", {})
        }
        
        self.worker_pool[worker_id] = worker_data
        
        await self.log_to_memory("worker_registered", {
            "worker_id": worker_id,
            "skills": worker_data["skills"],
            "pool_size": len(self.worker_pool)
        })
        
        # Process queued tasks if any
        await self._process_queued_tasks()
        
        return {
            "status": "registered",
            "worker_id": worker_id,
            "pool_size": len(self.worker_pool)
        }
    
    async def _update_worker_status(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Update worker status"""
        worker_id = content.get("worker_id")
        new_status = content.get("status")
        metadata = content.get("metadata", {})
        
        if worker_id not in self.worker_pool:
            return {"error": f"Worker {worker_id} not found"}
        
        old_status = self.worker_pool[worker_id]["status"]
        self.worker_pool[worker_id]["status"] = new_status
        self.worker_pool[worker_id]["last_activity"] = datetime.utcnow().isoformat()
        self.worker_pool[worker_id]["metadata"].update(metadata)
        
        if new_status == "idle" and old_status == "busy":
            self.worker_pool[worker_id]["current_task"] = None
            self.worker_pool[worker_id]["current_load"] = max(0, self.worker_pool[worker_id]["current_load"] - 1)
            
            # Process queued tasks
            await self._process_queued_tasks()
        
        await self.log_to_memory("worker_status_updated", {
            "worker_id": worker_id,
            "old_status": old_status,
            "new_status": new_status,
            "metadata": metadata
        })
        
        return {
            "worker_id": worker_id,
            "status": new_status,
            "updated_at": self.worker_pool[worker_id]["last_activity"]
        }
    
    async def _handle_task_completion(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Handle task completion from worker"""
        assignment_id = content.get("assignment_id")
        task_result = content.get("result", {})
        success = content.get("success", True)
        
        if assignment_id not in self.task_assignments:
            return {"error": f"Assignment {assignment_id} not found"}
        
        assignment = self.task_assignments[assignment_id]
        assignment["status"] = "completed" if success else "failed"
        assignment["completed_at"] = datetime.utcnow().isoformat()
        assignment["result"] = task_result
        assignment["success"] = success
        
        # Update worker
        worker_id = assignment["worker_id"]
        if worker_id in self.worker_pool:
            worker = self.worker_pool[worker_id]
            worker["status"] = "idle"
            worker["current_task"] = None
            worker["last_activity"] = datetime.utcnow().isoformat()
            
            # Update success rate
            total_tasks = worker.get("total_tasks", 0) + 1
            successful_tasks = worker.get("successful_tasks", 0) + (1 if success else 0)
            worker["success_rate"] = successful_tasks / total_tasks
            worker["total_tasks"] = total_tasks
            worker["successful_tasks"] = successful_tasks
        
        # Move to completed tasks
        self.completed_tasks.append(assignment)
        
        await self.log_to_memory("task_completed", {
            "assignment_id": assignment_id,
            "task_id": assignment["task_id"],
            "worker_id": worker_id,
            "success": success,
            "workflow_id": assignment.get("workflow_id")
        })
        
        # Send feedback to orchestrator
        await self._send_orchestrator_feedback(assignment, success, task_result)
        
        return {
            "assignment_id": assignment_id,
            "status": "completed" if success else "failed",
            "worker_id": worker_id
        }
    
    async def _send_orchestrator_feedback(self, assignment: Dict[str, Any], success: bool, result: Dict[str, Any]):
        """Send feedback to orchestrator about task completion"""
        feedback = {
            "workflow_id": assignment.get("workflow_id"),
            "task_id": assignment["task_id"],
            "assignment_id": assignment["id"],
            "status": "completed" if success else "failed",
            "result": result,
            "worker_id": assignment["worker_id"],
            "completed_at": assignment["completed_at"],
            "feedback_from": self.config.agent_id
        }
        
        await self.log_to_memory("orchestrator_feedback_sent", {
            "workflow_id": assignment.get("workflow_id"),
            "task_id": assignment["task_id"],
            "success": success
        })
        
        # In practice, this would send message to orchestrator
        print(f"[TaskManager] Feedback sent to orchestrator: Task {assignment['task_id']} {'completed' if success else 'failed'}")
    
    async def _process_queued_tasks(self):
        """Process tasks in queue when workers become available"""
        if not self.task_queue:
            return
        
        idle_workers = [w for w in self.worker_pool.values() if w["status"] == "idle"]
        if not idle_workers:
            return
        
        tasks_to_process = min(len(self.task_queue), len(idle_workers))
        
        for _ in range(tasks_to_process):
            if not self.task_queue:
                break
                
            queued_item = self.task_queue.pop(0)
            task = queued_item["task"]
            workflow_id = queued_item["workflow_id"]
            
            # Try to assign the task
            assignment_result = await self._assign_task({
                "task": task,
                "workflow_id": workflow_id
            })
            
            if assignment_result["status"] == "queued":
                # Put back if still can't assign
                self.task_queue.insert(0, queued_item)
                break
    
    async def _redistribute_tasks(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Redistribute tasks from failed/offline workers"""
        offline_worker_id = content.get("worker_id")
        
        if offline_worker_id not in self.worker_pool:
            return {"error": f"Worker {offline_worker_id} not found"}
        
        # Mark worker as offline
        self.worker_pool[offline_worker_id]["status"] = "offline"
        
        # Find tasks assigned to this worker
        tasks_to_redistribute = [
            assignment for assignment in self.task_assignments.values()
            if assignment["worker_id"] == offline_worker_id and assignment["status"] == "assigned"
        ]
        
        redistributed_count = 0
        for assignment in tasks_to_redistribute:
            # Cancel current assignment
            assignment["status"] = "cancelled"
            assignment["cancelled_at"] = datetime.utcnow().isoformat()
            
            # Re-queue the task
            task_info = {
                "task": {"id": assignment["task_id"]},  # Simplified - would need full task info
                "workflow_id": assignment.get("workflow_id"),
                "redistributed_from": offline_worker_id,
                "original_assignment": assignment["id"]
            }
            
            self.task_queue.append(task_info)
            redistributed_count += 1
        
        # Process queued tasks
        await self._process_queued_tasks()
        
        await self.log_to_memory("tasks_redistributed", {
            "offline_worker_id": offline_worker_id,
            "redistributed_count": redistributed_count,
            "queue_size": len(self.task_queue)
        })
        
        return {
            "offline_worker_id": offline_worker_id,
            "redistributed_tasks": redistributed_count,
            "status": "redistributed"
        }
    
    async def _get_worker_pool_status(self) -> Dict[str, Any]:
        """Get worker pool status"""
        total_workers = len(self.worker_pool)
        idle_workers = sum(1 for w in self.worker_pool.values() if w["status"] == "idle")
        busy_workers = sum(1 for w in self.worker_pool.values() if w["status"] == "busy")
        offline_workers = sum(1 for w in self.worker_pool.values() if w["status"] == "offline")
        
        return {
            "total_workers": total_workers,
            "idle_workers": idle_workers, 
            "busy_workers": busy_workers,
            "offline_workers": offline_workers,
            "queued_tasks": len(self.task_queue),
            "active_assignments": len([a for a in self.task_assignments.values() if a["status"] == "assigned"]),
            "completed_assignments": len(self.completed_tasks),
            "workers": list(self.worker_pool.values())
        }
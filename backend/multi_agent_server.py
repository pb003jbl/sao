"""
FastAPI Integration for Multi-Agent System
Provides REST API endpoints for the multi-agent workflow
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from datetime import datetime
import logging

from agents.runtime import get_runtime, MultiAgentRuntime
from motor.motor_asyncio import AsyncIOMotorDatabase
import os

logger = logging.getLogger(__name__)

# API Models
class UserRequest(BaseModel):
    """User request model"""
    input: str = Field(..., description="User input text")
    context: Optional[Dict[str, Any]] = Field(default=None, description="Optional context")

class HumanResponse(BaseModel):
    """Human response model"""
    request_id: str = Field(..., description="Request ID requiring human input")
    response: Any = Field(..., description="Human response")

class WorkerConfig(BaseModel):
    """Worker configuration model"""
    name: str = Field(..., description="Worker name")
    description: Optional[str] = Field(default="", description="Worker description")
    skills: List[str] = Field(default_factory=list, description="Worker skills")
    max_capacity: int = Field(default=3, description="Maximum concurrent tasks")

class ProtocolUpdate(BaseModel):
    """Protocol update model""" 
    updates: Dict[str, Any] = Field(..., description="Protocol updates")

# Database dependency (will be injected from main server.py)
async def get_database() -> AsyncIOMotorDatabase:
    """Get database instance - placeholder, will be overridden"""
    # This will be replaced by the actual database instance
    pass

# Create API router
agent_router = APIRouter(prefix="/api/agents", tags=["Multi-Agent System"])

@agent_router.post("/process", response_model=Dict[str, Any])
async def process_user_request(
    request: UserRequest,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Process user request through the multi-agent workflow
    
    This endpoint:
    1. Parses human intent via HITL Agent
    2. Checks if human intervention is needed
    3. Creates workflow via Orchestrator Agent
    4. Assigns tasks via Task Manager Agent
    5. Executes tasks on Worker Agents
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.process_user_request(request.input, request.context)
        return result
    except Exception as e:
        logger.error(f"Error processing user request: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.post("/human-response", response_model=Dict[str, Any])
async def provide_human_response(
    response: HumanResponse,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Provide human response for HITL requests
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.simulate_human_response(response.request_id, response.response)
        return result
    except Exception as e:
        logger.error(f"Error processing human response: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/workflow/{workflow_id}", response_model=Dict[str, Any])
async def get_workflow_status(
    workflow_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get status of a specific workflow
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.get_workflow_status(workflow_id)
        
        if "error" in result:
            raise HTTPException(status_code=404, detail=result["error"])
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting workflow status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/status", response_model=Dict[str, Any])
async def get_system_status(
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get overall system status including:
    - Agent states
    - Worker pool status  
    - Memory statistics
    - Active workflows
    - Protocol information
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.get_system_status()
        return result
    except Exception as e:
        logger.error(f"Error getting system status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.post("/workers", response_model=Dict[str, Any])
async def add_worker(
    worker_config: WorkerConfig,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Add new worker to the worker pool
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.add_worker(worker_config.dict())
        return result
    except Exception as e:
        logger.error(f"Error adding worker: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.delete("/workers/{worker_id}", response_model=Dict[str, Any])
async def remove_worker(
    worker_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Remove worker from the worker pool
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.remove_worker(worker_id)
        
        if "error" in result:
            raise HTTPException(status_code=404, detail=result["error"])
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing worker: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/workers", response_model=Dict[str, Any])
async def get_worker_pool(
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get worker pool status and information
    """
    try:
        runtime = await get_runtime(db)
        status = await runtime.get_system_status()
        return status.get("worker_pool", {})
    except Exception as e:
        logger.error(f"Error getting worker pool: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/protocols", response_model=List[Dict[str, Any]])
async def get_protocols(
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get all available protocols
    """
    try:
        runtime = await get_runtime(db)
        protocols = runtime.protocol_engine.list_protocols()
        return protocols
    except Exception as e:
        logger.error(f"Error getting protocols: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.put("/protocols/{protocol_id}", response_model=Dict[str, Any])
async def update_protocol(
    protocol_id: str,
    protocol_update: ProtocolUpdate,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Update protocol configuration
    """
    try:
        runtime = await get_runtime(db)
        result = await runtime.update_protocol(protocol_id, protocol_update.updates)
        return result
    except Exception as e:
        logger.error(f"Error updating protocol: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/memory/events", response_model=List[Dict[str, Any]])
async def get_memory_events(
    agent_id: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = 100,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get events from agentic memory
    """
    try:
        runtime = await get_runtime(db)
        events = await runtime.agentic_memory.get_events(agent_id, event_type, limit)
        return [event.dict() for event in events]
    except Exception as e:
        logger.error(f"Error getting memory events: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/memory/statistics", response_model=Dict[str, Any])
async def get_memory_statistics(
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get agentic memory statistics
    """
    try:
        runtime = await get_runtime(db)
        stats = await runtime.agentic_memory.get_statistics()
        return stats
    except Exception as e:
        logger.error(f"Error getting memory statistics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/hitl/pending", response_model=List[Dict[str, Any]])
async def get_pending_hitl_requests(
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get pending human-in-the-loop requests
    """
    try:
        runtime = await get_runtime(db)
        pending_requests = await runtime.hitl_agent.get_pending_requests()
        return pending_requests
    except Exception as e:
        logger.error(f"Error getting pending HITL requests: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@agent_router.get("/hitl/completed", response_model=List[Dict[str, Any]])
async def get_completed_hitl_requests(
    limit: int = 10,
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """
    Get completed human-in-the-loop requests
    """
    try:
        runtime = await get_runtime(db)
        completed_requests = await runtime.hitl_agent.get_completed_requests(limit)
        return completed_requests
    except Exception as e:
        logger.error(f"Error getting completed HITL requests: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Health check endpoint
@agent_router.get("/health", response_model=Dict[str, str])
async def health_check():
    """
    Health check endpoint for the multi-agent system
    """
    return {
        "status": "healthy",
        "service": "multi-agent-system",
        "timestamp": datetime.utcnow().isoformat()
    }
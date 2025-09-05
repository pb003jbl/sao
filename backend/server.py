from fastapi import FastAPI, APIRouter, Depends
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List
import uuid
from datetime import datetime

# Import multi-agent system
from multi_agent_server import agent_router

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get('DB_NAME', 'autogen_multiagent')]

# Create the main app without a prefix
app = FastAPI(
    title="Multi-Agent System with Autogen Core",
    description="Advanced multi-agent workflow system using Autogen Core",
    version="1.0.0"
)

# Create a router with the /api prefix for legacy endpoints
api_router = APIRouter(prefix="/api")

# Database dependency for multi-agent system
async def get_database() -> AsyncIOMotorDatabase:
    """Get database instance"""
    return db

# Update the multi-agent router to use our database
from multi_agent_server import agent_router

# Create a function to override the dependency
def override_agent_db_dependency():
    """Override database dependency in agent router"""
    from multi_agent_server import get_database as agent_get_database
    
    # Replace the dependency function
    import multi_agent_server
    multi_agent_server.get_database = get_database

# Define Models
class StatusCheck(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class StatusCheckCreate(BaseModel):
    client_name: str

# Legacy endpoints
@api_router.get("/")
async def root():
    return {
        "message": "Multi-Agent System with Autogen Core",
        "version": "1.0.0",
        "agents": {
            "hitl_agent": "Human-in-the-loop decision making",
            "orchestrator_agent": "Task breakdown and workflow orchestration", 
            "task_manager_agent": "Task assignment and worker management",
            "worker_agents": "Specialized task execution with MCP tools"
        },
        "endpoints": {
            "process_request": "/api/agents/process",
            "system_status": "/api/agents/status",
            "workflows": "/api/agents/workflow/{workflow_id}",
            "workers": "/api/agents/workers",
            "protocols": "/api/agents/protocols",
            "memory": "/api/agents/memory/events"
        }
    }

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.dict()
    status_obj = StatusCheck(**status_dict)
    _ = await db.status_checks.insert_one(status_obj.dict())
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    status_checks = await db.status_checks.find().to_list(1000)
    return [StatusCheck(**status_check) for status_check in status_checks]

# Include routers in the main app
app.include_router(api_router)

# Override dependency and include agent router
override_agent_db_dependency()
app.include_router(agent_router)  # Multi-agent system endpoints

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

"""
Worker Agent Implementation
Specialized worker agents that execute tasks using MCP tools
"""
from typing import Any, Dict, List, Optional, Callable
from datetime import datetime
import asyncio
import uuid
from autogen_core import MessageContext
from .base_agent import BaseAgentImpl, AgentConfig, AgentMessage

class MCPTool(dict):
    """MCP Tool representation"""
    def __init__(self, name: str, description: str, function: Callable, **kwargs):
        super().__init__({
            "name": name,
            "description": description,
            "function": function,
            "parameters": kwargs.get("parameters", {}),
            "category": kwargs.get("category", "general"),
            "version": kwargs.get("version", "1.0")
        })

class WorkerAgent(BaseAgentImpl):
    """
    Worker Agent
    - Specialized worker agents designed to complete tasks
    - Use MCP tools for task execution  
    - Independent workers that operate autonomously
    - Can use tools from MCP (Model Context Protocol)
    - Report back to Task Manager Agent
    """
    
    def __init__(self, worker_config: Dict[str, Any], mcp_tools: Optional[List[MCPTool]] = None):
        config = AgentConfig(
            agent_id=worker_config.get("id", str(uuid.uuid4())),
            agent_type="worker_agent",
            name=worker_config.get("name", "Worker Agent"), 
            description=worker_config.get("description", "Specialized task execution agent"),
            tools=worker_config.get("tools", [])
        )
        super().__init__(config)
        
        # Worker-specific configuration
        self.skills = worker_config.get("skills", [])
        self.max_capacity = worker_config.get("max_capacity", 3)
        self.current_load = 0
        self.current_tasks = {}
        self.task_history = []
        
        # MCP Tools
        self.mcp_tools = {}
        if mcp_tools:
            for tool in mcp_tools:
                self.mcp_tools[tool["name"]] = tool
        else:
            self._setup_default_tools()
        
        # Performance metrics
        self.total_tasks = 0
        self.successful_tasks = 0
        self.failed_tasks = 0
        self.average_completion_time = 0
        
    def _setup_default_tools(self):
        """Setup default MCP tools"""
        
        async def text_processing_tool(text: str, operation: str = "analyze") -> Dict[str, Any]:
            """Text processing tool"""
            await asyncio.sleep(1)  # Simulate processing
            
            if operation == "analyze":
                return {
                    "word_count": len(text.split()),
                    "character_count": len(text),
                    "sentiment": "neutral",  # Simplified
                    "key_topics": ["topic1", "topic2"]  # Simplified
                }
            elif operation == "summarize":
                return {
                    "summary": f"Summary of: {text[:100]}...",
                    "length": "short"
                }
            else:
                return {"error": f"Unknown operation: {operation}"}
        
        async def data_analysis_tool(data: List[Dict], analysis_type: str = "basic") -> Dict[str, Any]:
            """Data analysis tool"""
            await asyncio.sleep(2)  # Simulate processing
            
            return {
                "analysis_type": analysis_type,
                "record_count": len(data),
                "columns": list(data[0].keys()) if data else [],
                "statistics": {
                    "mean": 42.0,  # Simplified
                    "median": 40.0,
                    "std_dev": 5.2
                }
            }
        
        async def web_search_tool(query: str, limit: int = 5) -> Dict[str, Any]:
            """Web search tool"""
            await asyncio.sleep(1.5)  # Simulate search
            
            return {
                "query": query,
                "results": [
                    {
                        "title": f"Result {i+1} for {query}",
                        "url": f"https://example.com/result{i+1}",
                        "snippet": f"This is a snippet for result {i+1}"
                    }
                    for i in range(min(limit, 3))
                ],
                "total_found": limit
            }
        
        async def file_processing_tool(file_path: str, operation: str = "read") -> Dict[str, Any]:
            """File processing tool"""
            await asyncio.sleep(0.5)  # Simulate file operation
            
            if operation == "read":
                return {
                    "content": f"Content of {file_path}",
                    "size": 1024,
                    "format": "text"
                }
            elif operation == "write":
                return {
                    "status": "written",
                    "path": file_path
                }
            else:
                return {"error": f"Unknown operation: {operation}"}
        
        async def calculation_tool(expression: str) -> Dict[str, Any]:
            """Mathematical calculation tool"""
            try:
                # Simple calculator (in practice, use safe evaluation)
                result = eval(expression)  # WARNING: Don't use eval() in production
                return {
                    "expression": expression,
                    "result": result,
                    "type": type(result).__name__
                }
            except Exception as e:
                return {
                    "error": f"Calculation error: {str(e)}",
                    "expression": expression
                }
        
        # Register default tools
        self.mcp_tools = {
            "text_processing": MCPTool(
                name="text_processing",
                description="Process and analyze text content",
                function=text_processing_tool,
                parameters={"text": "string", "operation": "string"},
                category="text"
            ),
            "data_analysis": MCPTool(
                name="data_analysis", 
                description="Perform data analysis operations",
                function=data_analysis_tool,
                parameters={"data": "array", "analysis_type": "string"},
                category="data"
            ),
            "web_search": MCPTool(
                name="web_search",
                description="Search the web for information", 
                function=web_search_tool,
                parameters={"query": "string", "limit": "integer"},
                category="research"
            ),
            "file_processing": MCPTool(
                name="file_processing",
                description="Read and write files",
                function=file_processing_tool,
                parameters={"file_path": "string", "operation": "string"},
                category="file"
            ),
            "calculation": MCPTool(
                name="calculation",
                description="Perform mathematical calculations",
                function=calculation_tool,
                parameters={"expression": "string"},
                category="math"
            )
        }
    
    async def handle_message(self, message: AgentMessage, ctx: MessageContext) -> Any:
        """Handle incoming messages"""
        # Note: Worker agents don't log to agentic memory per the design
        
        if message.message_type == "execute_task":
            return await self._execute_task(message.content)
        elif message.message_type == "get_status":
            return await self._get_status()
        elif message.message_type == "get_capabilities":
            return await self._get_capabilities()
        elif message.message_type == "cancel_task":
            return await self._cancel_task(message.content)
        elif message.message_type == "add_tool":
            return await self._add_tool(message.content)
        else:
            return {"error": f"Unknown message type: {message.message_type}"}
    
    async def _execute_task(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Execute assigned task"""
        task = content.get("task", {})
        assignment_id = content.get("assignment_id")
        
        if self.current_load >= self.max_capacity:
            return {
                "status": "rejected",
                "reason": "at_capacity",
                "current_load": self.current_load,
                "max_capacity": self.max_capacity
            }
        
        # Update status
        await self.update_state("busy", task.get("id"))
        self.current_load += 1
        
        task_id = task.get("id", str(uuid.uuid4()))
        start_time = datetime.utcnow()
        
        try:
            # Analyze task and determine required tools
            required_tools = await self._analyze_task_requirements(task)
            
            # Execute task using appropriate tools
            result = await self._perform_task_execution(task, required_tools)
            
            # Calculate completion time
            end_time = datetime.utcnow()
            completion_time = (end_time - start_time).total_seconds()
            
            # Update metrics
            self.total_tasks += 1
            self.successful_tasks += 1
            self._update_average_completion_time(completion_time)
            
            # Update status
            self.current_load -= 1
            await self.update_state("idle")
            
            # Record in history
            self.task_history.append({
                "task_id": task_id,
                "assignment_id": assignment_id,
                "status": "completed",
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "completion_time": completion_time,
                "tools_used": required_tools,
                "result": result
            })
            
            return {
                "status": "completed",
                "task_id": task_id,
                "assignment_id": assignment_id,
                "result": result,
                "completion_time": completion_time,
                "tools_used": required_tools
            }
            
        except Exception as e:
            # Handle task failure
            end_time = datetime.utcnow()
            completion_time = (end_time - start_time).total_seconds()
            
            self.total_tasks += 1
            self.failed_tasks += 1
            self.current_load -= 1
            await self.update_state("idle")
            
            # Record failure in history
            self.task_history.append({
                "task_id": task_id,
                "assignment_id": assignment_id,
                "status": "failed",
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "completion_time": completion_time,
                "error": str(e)
            })
            
            return {
                "status": "failed",
                "task_id": task_id,
                "assignment_id": assignment_id,
                "error": str(e),
                "completion_time": completion_time
            }
    
    async def _analyze_task_requirements(self, task: Dict[str, Any]) -> List[str]:
        """Analyze task to determine required tools"""
        title = task.get("title", "").lower()
        description = task.get("description", "").lower()
        required_skills = task.get("required_skills", [])
        
        tools_needed = []
        
        # Map skills/keywords to tools
        if "text" in description or "writing" in required_skills:
            tools_needed.append("text_processing")
        
        if "data" in description or "analysis" in title or "data_analysis" in required_skills:
            tools_needed.append("data_analysis")
            
        if "research" in description or "search" in title or "web_search" in required_skills:
            tools_needed.append("web_search")
            
        if "file" in description or "document" in title:
            tools_needed.append("file_processing")
            
        if "calculate" in description or "math" in title or "calculation" in required_skills:
            tools_needed.append("calculation")
        
        # If no specific tools identified, use text processing as default
        if not tools_needed:
            tools_needed.append("text_processing")
        
        # Filter to only tools we have available
        available_tools = [tool for tool in tools_needed if tool in self.mcp_tools]
        
        return available_tools
    
    async def _perform_task_execution(self, task: Dict[str, Any], required_tools: List[str]) -> Dict[str, Any]:
        """Perform actual task execution using MCP tools"""
        task_result = {
            "task_id": task.get("id"),
            "task_title": task.get("title"),
            "execution_steps": [],
            "outputs": {}
        }
        
        # Execute each required tool
        for tool_name in required_tools:
            if tool_name not in self.mcp_tools:
                continue
                
            tool = self.mcp_tools[tool_name]
            
            try:
                # Prepare tool parameters based on task
                params = await self._prepare_tool_parameters(task, tool_name)
                
                # Execute tool
                tool_result = await tool["function"](**params)
                
                task_result["execution_steps"].append({
                    "tool": tool_name,
                    "status": "success",
                    "parameters": params
                })
                
                task_result["outputs"][tool_name] = tool_result
                
            except Exception as e:
                task_result["execution_steps"].append({
                    "tool": tool_name,
                    "status": "error",
                    "error": str(e)
                })
        
        # Generate final result summary
        task_result["summary"] = await self._generate_task_summary(task, task_result["outputs"])
        
        return task_result
    
    async def _prepare_tool_parameters(self, task: Dict[str, Any], tool_name: str) -> Dict[str, Any]:
        """Prepare parameters for tool execution based on task"""
        params = {}
        
        if tool_name == "text_processing":
            params = {
                "text": task.get("description", ""),
                "operation": "analyze"
            }
        elif tool_name == "data_analysis":
            # Simulate data based on task
            params = {
                "data": [{"value": i, "category": f"cat_{i%3}"} for i in range(10)],
                "analysis_type": "basic"
            }
        elif tool_name == "web_search":
            params = {
                "query": task.get("title", "general search"),
                "limit": 3
            }
        elif tool_name == "file_processing":
            params = {
                "file_path": f"/tmp/task_{task.get('id', 'unknown')}.txt",
                "operation": "read"
            }
        elif tool_name == "calculation":
            # Extract any numbers or expressions from task description
            params = {
                "expression": "2 + 2"  # Simplified - would parse from task
            }
        
        return params
    
    async def _generate_task_summary(self, task: Dict[str, Any], tool_outputs: Dict[str, Any]) -> str:
        """Generate summary of task execution"""
        summary_parts = [
            f"Task '{task.get('title', 'Untitled')}' completed successfully.",
            f"Used {len(tool_outputs)} tools for processing."
        ]
        
        for tool_name, output in tool_outputs.items():
            if isinstance(output, dict) and "error" not in output:
                summary_parts.append(f"- {tool_name}: Processed successfully")
            elif isinstance(output, dict) and "error" in output:
                summary_parts.append(f"- {tool_name}: Error - {output['error']}")
        
        return " ".join(summary_parts)
    
    async def _get_status(self) -> Dict[str, Any]:
        """Get worker status"""
        return {
            "worker_id": self.config.agent_id,
            "name": self.config.name,
            "status": self.state.status,
            "current_load": self.current_load,
            "max_capacity": self.max_capacity,
            "current_task": self.state.current_task,
            "skills": self.skills,
            "available_tools": list(self.mcp_tools.keys()),
            "performance": {
                "total_tasks": self.total_tasks,
                "successful_tasks": self.successful_tasks,
                "failed_tasks": self.failed_tasks,
                "success_rate": self.successful_tasks / max(self.total_tasks, 1),
                "average_completion_time": self.average_completion_time
            },
            "last_activity": self.state.last_activity.isoformat()
        }
    
    async def _get_capabilities(self) -> Dict[str, Any]:
        """Get worker capabilities"""
        return {
            "worker_id": self.config.agent_id,
            "skills": self.skills,
            "max_capacity": self.max_capacity,
            "tools": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "category": tool["category"],
                    "parameters": tool["parameters"]
                }
                for tool in self.mcp_tools.values()
            ]
        }
    
    async def _cancel_task(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Cancel currently running task"""
        task_id = content.get("task_id")
        
        if self.state.current_task == task_id:
            await self.update_state("idle")
            self.current_load = max(0, self.current_load - 1)
            
            return {
                "status": "cancelled",
                "task_id": task_id,
                "worker_id": self.config.agent_id
            }
        else:
            return {
                "error": f"Task {task_id} not currently running",
                "current_task": self.state.current_task
            }
    
    async def _add_tool(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """Add new MCP tool to worker"""
        tool_config = content.get("tool", {})
        
        if "name" not in tool_config or "function" not in tool_config:
            return {"error": "Tool must have name and function"}
        
        tool = MCPTool(**tool_config)
        self.mcp_tools[tool["name"]] = tool
        
        return {
            "status": "added",
            "tool_name": tool["name"],
            "total_tools": len(self.mcp_tools)
        }
    
    def _update_average_completion_time(self, completion_time: float):
        """Update average completion time"""
        if self.successful_tasks == 1:
            self.average_completion_time = completion_time
        else:
            # Running average
            self.average_completion_time = (
                (self.average_completion_time * (self.successful_tasks - 1) + completion_time) 
                / self.successful_tasks
            )
    
    async def get_task_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent task history"""
        return sorted(self.task_history, key=lambda x: x["start_time"], reverse=True)[:limit]
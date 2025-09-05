"""
Example Usage of Multi-Agent System with Autogen Core
Demonstrates how your workflow design maps to Autogen Core implementation
"""
import asyncio
import json
from motor.motor_asyncio import AsyncIOMotorClient
from agents.runtime import MultiAgentRuntime
from agents.protocols import ProtocolEngine, Protocol, ProtocolRule, ProtocolType

async def main():
    """
    Demonstrate the multi-agent workflow with various examples
    """
    
    # Setup database connection
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client["autogen_multiagent_demo"]
    
    # Initialize runtime
    print("🚀 Initializing Multi-Agent Runtime System...")
    runtime = MultiAgentRuntime(db)
    await runtime.start()
    
    print("✅ Multi-Agent System Started Successfully!")
    print(f"📊 System Status: {await runtime.get_system_status()}")
    print("\n" + "="*80)
    
    # Example 1: Simple Task Processing
    print("📝 Example 1: Simple Task Processing")
    print("-" * 40)
    
    result1 = await runtime.process_user_request(
        "Generate a report on the latest AI trends",
        context={"priority": "high", "department": "research"}
    )
    
    print(f"Request Result: {json.dumps(result1, indent=2)}")
    
    if result1.get("workflow_id"):
        # Check workflow status
        await asyncio.sleep(2)  # Allow some processing time
        status = await runtime.get_workflow_status(result1["workflow_id"])
        print(f"Workflow Status: {json.dumps(status, indent=2)}")
    
    print("\n" + "="*80)
    
    # Example 2: Complex Multi-Step Task
    print("📊 Example 2: Complex Multi-Step Analysis")
    print("-" * 40)
    
    result2 = await runtime.process_user_request(
        "Perform comprehensive data analysis on customer behavior patterns and create visualization dashboard",
        context={"complexity": 8, "timeline": "urgent"}
    )
    
    print(f"Complex Task Result: {json.dumps(result2, indent=2)}")
    print("\n" + "="*80)
    
    # Example 3: Human-in-the-Loop Required
    print("🤝 Example 3: Human-in-the-Loop Workflow")
    print("-" * 40)
    
    result3 = await runtime.process_user_request(
        "This is a highly complex and sensitive financial analysis that requires human oversight",
        context={"user_request_human": True, "complexity": 9}
    )
    
    print(f"HITL Result: {json.dumps(result3, indent=2)}")
    
    if result3.get("status") == "pending_human_input":
        # Simulate human response
        request_id = result3.get("request_id")
        human_response = await runtime.simulate_human_response(
            request_id, 
            {"approved": True, "feedback": "Proceed with analysis"}
        )
        print(f"Human Response Processed: {json.dumps(human_response, indent=2)}")
    
    print("\n" + "="*80)
    
    # Example 4: Worker Management
    print("👷 Example 4: Dynamic Worker Management")
    print("-" * 40)
    
    # Add specialized worker
    new_worker_result = await runtime.add_worker({
        "name": "AI Specialist Worker",
        "description": "Specialized in AI and machine learning tasks",
        "skills": ["machine_learning", "deep_learning", "model_training", "ai_analysis"],
        "max_capacity": 2
    })
    
    print(f"New Worker Added: {json.dumps(new_worker_result, indent=2)}")
    
    # Get worker pool status
    worker_status = await runtime.get_system_status()
    print(f"Worker Pool Status: {json.dumps(worker_status['worker_pool'], indent=2)}")
    
    print("\n" + "="*80)
    
    # Example 5: Protocol Customization
    print("⚙️ Example 5: Custom Protocol Configuration")
    print("-" * 40)
    
    # Create custom protocol
    custom_protocol = Protocol(
        id="custom_urgency_protocol",
        name="Custom Urgency Protocol",
        type=ProtocolType.TASK_ACCEPTANCE,
        description="Custom protocol for handling urgent tasks",
        rules=[
            ProtocolRule(
                id="urgent_priority",
                condition="task.priority == 'urgent' AND available_workers > 0",
                action="accept_task_immediately",
                priority=1
            ),
            ProtocolRule(
                id="urgent_escalation",
                condition="task.priority == 'urgent' AND available_workers == 0",
                action="escalate_to_human",
                priority=1
            )
        ]
    )
    
    # Register custom protocol
    runtime.protocol_engine.register_protocol(custom_protocol)
    
    # Test with urgent task
    urgent_result = await runtime.process_user_request(
        "URGENT: System security breach analysis needed immediately",
        context={"priority": "urgent", "security_level": "critical"}
    )
    
    print(f"Urgent Task Result: {json.dumps(urgent_result, indent=2)}")
    
    print("\n" + "="*80)
    
    # Example 6: Memory and Event Tracking  
    print("🧠 Example 6: Agentic Memory and Event Tracking")
    print("-" * 40)
    
    # Get memory statistics
    memory_stats = await runtime.agentic_memory.get_statistics()
    print(f"Memory Statistics: {json.dumps(memory_stats, indent=2)}")
    
    # Get recent events
    recent_events = await runtime.agentic_memory.get_events(limit=5)
    print(f"Recent Events: {len(recent_events)} events found")
    for event in recent_events:
        print(f"  - {event.event_type} by {event.agent_type} at {event.timestamp}")
    
    print("\n" + "="*80)
    
    # Final System Status
    print("📈 Final System Status")
    print("-" * 40)
    
    final_status = await runtime.get_system_status()
    print(f"Total Agents: {final_status['total_agents']}")
    print(f"Active Workflows: {final_status['active_workflows']}")
    print(f"Total Memory Events: {final_status['memory_statistics']['total_events']}")
    print(f"Available Workers: {final_status['worker_pool']['idle_workers']}")
    print(f"Completed Tasks: {final_status['worker_pool']['completed_assignments']}")
    
    print("\n" + "="*80)
    print("✨ Multi-Agent System Demo Completed!")
    print("🎯 Your workflow design has been successfully implemented with Autogen Core")
    
    # Cleanup
    await runtime.stop()
    client.close()

if __name__ == "__main__":
    """
    Run this example to see your multi-agent workflow in action:
    
    Your Original Design → Autogen Core Implementation:
    
    1. HITL Agent → HITLAgent class with protocol-based decisions
    2. Orchestrator Agent → OrchestratorAgent class with task breakdown
    3. Task Manager Agent → TaskManagerAgent class with worker assignment  
    4. Worker Agents Pool → WorkerAgent class with MCP tools
    5. Agentic Memory → AgenticMemory class with event logging
    6. Protocols → ProtocolEngine class with dynamic rule evaluation
    7. MCP Tools → MCPTool integration in WorkerAgent
    
    The system maintains your exact workflow while leveraging Autogen Core's
    robust agent framework for reliability and scalability.
    """
    asyncio.run(main())
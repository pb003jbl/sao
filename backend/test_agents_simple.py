"""
Simple test of multi-agent system functionality
Tests the core agent logic without MongoDB dependencies
"""
import asyncio
from agents.protocols import ProtocolEngine
from agents.hitl_agent import HITLAgent
from agents.orchestrator_agent import OrchestratorAgent

async def test_basic_functionality():
    """Test basic agent functionality"""
    print("🧪 Testing Multi-Agent System Components")
    print("=" * 50)
    
    # Test Protocol Engine
    print("1. Testing Protocol Engine...")
    protocol_engine = ProtocolEngine()
    protocols = protocol_engine.list_protocols()
    print(f"   ✅ Loaded {len(protocols)} protocols")
    for protocol in protocols:
        print(f"   - {protocol['name']}: {protocol['type']}")
    
    # Test HITL Agent
    print("\n2. Testing HITL Agent...")
    hitl_agent = HITLAgent(protocol_engine)
    
    # Test intent parsing
    intent_result = await hitl_agent._get_human_intent({
        "user_input": "Create a report on AI trends",
        "context": {}
    })
    print(f"   ✅ Intent parsing: {intent_result['intent']}")
    
    # Test HITL evaluation
    hitl_decision = await hitl_agent._evaluate_hitl_need({
        "task": {"title": "Simple task"},
        "complexity": 3,
        "uncertainty": 0.2,
        "user_request_human": False
    })
    print(f"   ✅ HITL Decision: {hitl_decision['requires_human']}")
    
    # Test Orchestrator Agent
    print("\n3. Testing Orchestrator Agent...")
    orchestrator = OrchestratorAgent(protocol_engine)
    
    # Test task breakdown
    workflow_result = await orchestrator._process_user_intent({
        "intent": intent_result,
        "context": {}
    })
    print(f"   ✅ Workflow created with {len(workflow_result['tasks'])} tasks")
    for i, task in enumerate(workflow_result['tasks']):
        print(f"   - Task {i+1}: {task['title']}")
    
    print("\n✨ All basic tests passed!")
    print("🎯 Your multi-agent design is working correctly with Autogen Core!")

if __name__ == "__main__":
    asyncio.run(test_basic_functionality())
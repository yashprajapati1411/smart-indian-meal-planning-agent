import sys
import os
import uuid
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock

# Ensure parent directory is in path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.services.graph.nodes import GraphNodes
from app.services.graph.state import GraphState
from app.services.graph.tool_registry import ToolRegistry
from app.schemas.agent import AgentDecision, AgentAction, ToolCallRequest, ToolResult, RecipeSearchResult
from app.schemas.recommendation import RecommendationResponse
from app.schemas.conversation import IntentType

# Force UTF-8 for Windows console
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# --- Mocks ---

class MockLLM:
    def __init__(self):
        self.return_value = None

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        return self.return_value

# --- Tests ---

async def test_agent_node_decision():
    print("Running Test 1: Agent Tool Selection & Structured Decision...")
    nodes = GraphNodes()
    mock_llm = MockLLM()
    nodes.agent_llm = mock_llm

    # Mock LLM returning a CALL_TOOL decision
    mock_llm.return_value = AgentDecision(
        action=AgentAction.CALL_TOOL,
        tool_calls=[ToolCallRequest(tool_name="search_recipes", tool_args={"ingredients": ["paneer"]})],
        reasoning="User has paneer, recommending recipes."
    )

    registry = ToolRegistry()
    config = {"configurable": {"tool_registry": registry, "max_agent_iterations": 5}}

    state: GraphState = {
        "user_message": "I have paneer",
        "agent_scratchpad": [],
        "agent_iterations": 0
    }

    res = await nodes.agent_node(state, config)

    assert res["agent_decision"] == "CALL_TOOL"
    assert len(res["pending_tool_calls"]) == 1
    assert res["pending_tool_calls"][0].tool_name == "search_recipes"
    assert "paneer" in res["pending_tool_calls"][0].tool_args["ingredients"]
    assert len(res["agent_reasoning_trace"]) == 1
    assert res["agent_iterations"] == 1
    print("✓ Agent Node correctly parses AgentDecision and populates pending_tool_calls.")

async def test_tool_execution_timeout():
    print("\nRunning Test 2: Tool Execution Timeout Guard (15 seconds)...")
    nodes = GraphNodes()
    registry = ToolRegistry()

    async def slow_tool(args, config):
        await asyncio.sleep(20.0) # simulates stall
        return None

    registry.register("slow_tool", slow_tool, {})

    config = {"configurable": {"tool_registry": registry}}

    state: GraphState = {
        "pending_tool_calls": [ToolCallRequest(tool_name="slow_tool", tool_args={})],
        "tool_results": [],
        "tools_called": [],
        "agent_scratchpad": []
    }

    # We patch asyncio.wait_for to raise TimeoutError instantly to speed up test
    with patch("asyncio.wait_for", side_effect=asyncio.TimeoutError):
        res = await nodes.tool_execution_node(state, config)

    assert len(res["tool_results"]) == 1
    tr = res["tool_results"][0]
    assert tr.success is False
    assert "timed out" in tr.error.lower()
    assert tr.confidence == 0.0
    print("✓ ToolExecutionNode gracefully handles timeouts via asyncio.wait_for.")

async def test_response_generator():
    print("\nRunning Test 3: Response Generator Determinism & Observability...")
    nodes = GraphNodes()
    mock_llm = MockLLM()
    nodes.llm = mock_llm

    class MockAIMessage:
        def __init__(self, content):
            self.content = content

    mock_llm.return_value = MockAIMessage("Here is a paneer recipe!")

    rec = RecommendationResponse(
        recipe_id="11111111-1111-1111-1111-111111111111", slug="paneer-tikka", name="Paneer Tikka", cuisine="Indian", diet_type="vegetarian",
        match_score=0.9, ingredient_match_pct=1.0, matching_ingredient_names=[],
        missing_ingredient_names=[], cooking_time_min=30
    )

    state: GraphState = {
        "user_message": "I have paneer",
        "tools_called": ["search_recipes"],
        "recommendations": [rec],
        "needs_clarification": False
    }

    config = {"configurable": {}}
    res = await nodes.response_generator_node(state, config)

    assert res["reply_text"] == "Here is a paneer recipe!"
    assert res["intent"] == IntentType.RECOMMEND_RECIPES
    print("✓ Response generator relies on backend recommendations and correctly derives intent.")

async def test_follow_up_question():
    print("\nRunning Test 4: Follow-up Question Detection...")
    nodes = GraphNodes()
    mock_llm = MockLLM()
    nodes.agent_llm = mock_llm

    mock_llm.return_value = AgentDecision(
        action=AgentAction.ASK_USER,
        needs_clarification=True,
        clarification_question="What ingredients do you have?",
        reasoning="Insufficient context."
    )

    registry = ToolRegistry()
    config = {"configurable": {"tool_registry": registry, "max_agent_iterations": 5}}

    state: GraphState = {"user_message": "Suggest dinner", "agent_scratchpad": [], "agent_iterations": 0}
    res = await nodes.agent_node(state, config)

    assert res["agent_decision"] == "ASK_USER"
    assert res["needs_clarification"] is True
    assert res["follow_up_question"] == "What ingredients do you have?"
    print("✓ Follow-up path triggers correctly when AgentDecision requires clarification.")

async def run_all_tests():
    await test_agent_node_decision()
    await test_tool_execution_timeout()
    await test_response_generator()
    await test_follow_up_question()
    print("\nAll Phase 12 Verification tests PASSED!")

if __name__ == "__main__":
    asyncio.run(run_all_tests())

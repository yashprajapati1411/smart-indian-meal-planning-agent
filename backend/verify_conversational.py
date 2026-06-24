import sys
import os
import uuid
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

# Make sure backend/ directory is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.api.deps import (
    get_recipe_repository,
    get_ingredient_repository,
    get_preference_repository,
    get_session_repository,
    get_message_repository
)
from app.repositories.recipe import RecipeRepository
from app.repositories.ingredient import IngredientRepository
from app.repositories.preference import PreferenceRepository
from app.models.database import Recipe, Ingredient, Preference
from app.schemas.conversation import IntentType

client = TestClient(app)

def setup_mock_db():
    mock_db = AsyncMock()

    class MockScalarResult:
        def __init__(self, items):
            self.items = items
        def all(self):
            return self.items
        def first(self):
            return self.items[0] if self.items else None

    class MockResult:
        def __init__(self, items):
            self.items = items
        def scalars(self):
            return MockScalarResult(self.items)

    async def mock_execute(statement, *args, **kwargs):
        stmt_str = str(statement).lower()
        if "from preferences" in stmt_str or "preferences." in stmt_str:
            return MockResult([Preference(
                user_id=uuid.uuid4(),
                diet_type="vegetarian",
                favorite_cuisines=["Indian", "Italian"],
                allergies=[],
                disliked_ingredients=[]
            )])
        elif "from ingredients" in stmt_str or "ingredients." in stmt_str:
            return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
        elif "from recipes" in stmt_str or "recipes." in stmt_str:
            from datetime import datetime, timezone
            r = Recipe(
                id=uuid.uuid4(),
                name="Paneer Tikka",
                slug="paneer-tikka",
                cuisine="Indian",
                cooking_time_min=30,
                diet_type="vegetarian",
                meal_type="lunch",
                created_at=datetime.now(timezone.utc)
            )
            r.recipe_ingredients = []
            return MockResult([r])
        return MockResult([])

    mock_db.execute = mock_execute
    return mock_db


class MockSessionRepo:
    def __init__(self):
        self.db = AsyncMock()
    async def create_session(self, user_id=None, title=None):
        from app.models.database import ConversationSession
        return ConversationSession(id=uuid.uuid4(), user_id=user_id, title=title)
    async def update_session_activity(self, session_id, intent=None):
        pass

class MockMessageRepo:
    def __init__(self):
        self.db = AsyncMock()
    async def get_recent_messages(self, session_id, limit=10):
        return []
    async def add_message(self, session_id, role, content, intent_snapshot=None, parsed_entities=None):
        from app.models.database import ConversationMessage
        return ConversationMessage(id=uuid.uuid4(), session_id=session_id)

def apply_mocks():
    mock_db = setup_mock_db()
    app.dependency_overrides.clear()
    app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
    app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
    app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)
    app.dependency_overrides[get_session_repository] = lambda: MockSessionRepo()
    app.dependency_overrides[get_message_repository] = lambda: MockMessageRepo()

def test_recommendation_intent():
    print("Testing Recommendation Intent...")
    req = {
        "message": "I have paneer and tomato, suggest something."
    }
    response = client.post("/api/v1/chat", json=req)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    data = response.json()["data"]
    print("DEBUG DATA:", data)
    assert data["intent_detected"] == IntentType.RECOMMEND_RECIPES
    assert data["recommendations"] is not None
    assert data["meal_plan"] is None
    print(f"[OK] Recommendation Intent: {data['reply_text']}")

def test_meal_plan_intent():
    print("Testing Meal Plan Intent...")
    req = {
        "message": "Give me a 3 day meal plan with high protein."
    }
    response = client.post("/api/v1/chat", json=req)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    data = response.json()["data"]

    assert data["intent_detected"] == IntentType.GENERATE_MEAL_PLAN
    assert data["meal_plan"] is not None
    assert data["recommendations"] is None
    assert data["metadata"]["extracted_days"] == 3
    print(f"[OK] Meal Plan Intent: {data['reply_text']}")

def test_unknown_intent():
    print("Testing Unknown Intent...")
    req = {
        "message": "   "
    }
    response = client.post("/api/v1/chat", json=req)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    data = response.json()["data"]

    assert data["intent_detected"] == IntentType.UNKNOWN
    print(f"[OK] Unknown Intent properly handled: {data['reply_text']}")

def run_tests():
    try:
        apply_mocks()
        from unittest.mock import patch, AsyncMock
        from app.schemas.agent import AgentDecision, AgentAction, ToolCallRequest
        from app.schemas.conversation import IntentType

        class MockExtractionLLM:
            async def ainvoke(self, messages, *args, **kwargs):
                if len(messages) >= 2 and hasattr(messages[-2], 'type') and messages[-2].type == 'tool':
                    return AgentDecision(action=AgentAction.RESPOND)

                user_msg = ""
                for m in reversed(messages):
                    if hasattr(m, 'type') and m.type == 'human':
                        user_msg = str(m.content).lower()
                        break

                if not user_msg:
                    user_msg = str(messages).lower()

                if "3 day meal plan" in user_msg:
                    return AgentDecision(
                        action=AgentAction.CALL_TOOL,
                        tool_calls=[ToolCallRequest(tool_name="generate_meal_plan", tool_args={"days": 3})]
                    )
                elif "paneer and tomato" in user_msg:
                    return AgentDecision(
                        action=AgentAction.CALL_TOOL,
                        tool_calls=[ToolCallRequest(tool_name="search_recipes", tool_args={"ingredients": ["paneer", "tomato"]})]
                    )
                else:
                    return AgentDecision(action=AgentAction.RESPOND)

        class MockLLMResponse:
            def __init__(self, content):
                self.content = content

        class MockReplyLLM:
            async def ainvoke(self, messages, *args, **kwargs):
                return MockLLMResponse(content="Mocked LLM Reply")

        with patch('app.services.graph.nodes.ChatGoogleGenerativeAI') as MockChatGoogle:
            mock_llm_instance = MockChatGoogle.return_value
            mock_llm_instance.ainvoke.side_effect = MockReplyLLM().ainvoke
            mock_extraction = AsyncMock()
            mock_extraction.ainvoke.side_effect = MockExtractionLLM().ainvoke
            mock_llm_instance.with_structured_output.return_value = mock_extraction

            test_recommendation_intent()
            test_meal_plan_intent()
            test_unknown_intent()

            print("\nAll Conversational API tests PASSED!")
    except AssertionError as e:
        print(f"\n[ERROR] Verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Unexpected exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    run_tests()

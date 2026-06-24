import sys
import os
import uuid
from unittest.mock import AsyncMock, patch

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from fastapi.testclient import TestClient
from app.api.deps import (
    get_session_repository,
    get_message_repository,
    get_recipe_repository,
    get_ingredient_repository,
    get_preference_repository
)
from app.schemas.conversation import IntentType
from app.models.database import ConversationSession, ConversationMessage, Ingredient, Preference
from app.services.graph.nodes import ExtractionSchema

client = TestClient(app)

class MockSessionRepo:
    def __init__(self):
        self.sessions = {}
        self.db = AsyncMock()

    async def create_session(self, user_id=None, title=None):
        sess = ConversationSession(id=uuid.uuid4(), user_id=user_id, title=title)
        self.sessions[sess.id] = sess
        return sess

    async def get_user_sessions(self, user_id, limit=20):
        return [s for s in self.sessions.values() if s.user_id == user_id]

    async def get_session_with_messages(self, session_id):
        return self.sessions.get(session_id)

    async def update_session_activity(self, session_id, intent=None):
        if session_id in self.sessions:
            if intent:
                self.sessions[session_id].last_intent = intent

class MockMessageRepo:
    def __init__(self):
        self.messages = []
        self.db = AsyncMock()

    async def add_message(self, session_id, role, content, intent_snapshot=None, parsed_entities=None):
        msg = ConversationMessage(
            id=uuid.uuid4(),
            session_id=session_id,
            role=role,
            content=content,
            intent_snapshot=intent_snapshot,
            parsed_entities=parsed_entities
        )
        self.messages.append(msg)
        return msg

    async def get_recent_messages(self, session_id, limit=10):
        session_msgs = [m for m in self.messages if str(m.session_id) == str(session_id)]
        return session_msgs[-limit:]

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
            return MockResult([])
        elif "from ingredients" in stmt_str or "ingredients." in stmt_str:
            if "chicken" in stmt_str:
                return MockResult([Ingredient(id=uuid.uuid4(), name="Chicken", slug="chicken")])
            if "tomato" in stmt_str:
                return MockResult([Ingredient(id=uuid.uuid4(), name="Tomato", slug="tomato")])
            if "paneer" in stmt_str:
                return MockResult([Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer")])
            return MockResult([])
        elif "from recipes" in stmt_str or "recipes." in stmt_str:
            return MockResult([])
        return MockResult([])

    mock_db.execute = mock_execute
    return mock_db

def apply_mocks():
    session_repo = MockSessionRepo()
    message_repo = MockMessageRepo()

    from app.services.ingredient_parser import IngredientParserService
    from app.services.conversational import ConversationalService
    from app.models.database import Ingredient
    from app.repositories.recipe import RecipeRepository
    from app.repositories.ingredient import IngredientRepository
    from app.repositories.preference import PreferenceRepository

    mock_db = setup_mock_db()

    class MockIngredientParser:
        async def parse(self, raw_text, selected_ids, db=None):
            ingredients = []
            if raw_text and "paneer" in raw_text.lower():
                ingredients.append(Ingredient(id=uuid.uuid4(), name="Paneer", slug="paneer"))
            if raw_text and "tomato" in raw_text.lower():
                ingredients.append(Ingredient(id=uuid.uuid4(), name="Tomato", slug="tomato"))
            if raw_text and "chicken" in raw_text.lower():
                ingredients.append(Ingredient(id=uuid.uuid4(), name="Chicken", slug="chicken"))
            return ingredients

    app.dependency_overrides.clear()
    app.dependency_overrides[get_session_repository] = lambda: session_repo
    app.dependency_overrides[get_message_repository] = lambda: message_repo
    app.dependency_overrides[get_recipe_repository] = lambda: RecipeRepository(mock_db)
    app.dependency_overrides[get_ingredient_repository] = lambda: IngredientRepository(mock_db)
    app.dependency_overrides[get_preference_repository] = lambda: PreferenceRepository(mock_db)

    from app.api.deps import get_ingredient_parser_service
    app.dependency_overrides[get_ingredient_parser_service] = lambda: MockIngredientParser()

    return session_repo, message_repo

# Mocking LLMs
from app.schemas.agent import AgentDecision, AgentAction, ToolCallRequest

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

        if "chicken" in user_msg:
            return AgentDecision(
                action=AgentAction.CALL_TOOL,
                tool_calls=[ToolCallRequest(tool_name="search_recipes", tool_args={"ingredients": ["Chicken"]})]
            )
        if "paneer" in user_msg and "tomato" in user_msg:
            return AgentDecision(
                action=AgentAction.CALL_TOOL,
                tool_calls=[ToolCallRequest(tool_name="search_recipes", tool_args={"ingredients": ["Paneer", "Tomato"]})]
            )
        if "meal plan" in user_msg:
            return AgentDecision(
                action=AgentAction.CALL_TOOL,
                tool_calls=[ToolCallRequest(tool_name="generate_meal_plan", tool_args={"days": 3})]
            )
        return AgentDecision(action=AgentAction.RESPOND)

class MockLLMResponse:
    def __init__(self, content):
        self.content = content

class MockReplyLLM:
    async def ainvoke(self, messages, *args, **kwargs):
        return MockLLMResponse(content="Mocked LLM Reply")

def run_tests():
    print("Testing Phase 10: LangGraph Memory & Session Layer...")
    session_repo, message_repo = apply_mocks()

    with patch('app.services.graph.nodes.ChatGoogleGenerativeAI') as MockChatGoogle:
        # We need the extraction LLM to be mocked. ChatGoogleGenerativeAI.with_structured_output is called.
        mock_llm_instance = MockChatGoogle.return_value
        mock_llm_instance.ainvoke.side_effect = MockReplyLLM().ainvoke

        mock_extraction_llm = AsyncMock()
        mock_extraction_llm.ainvoke.side_effect = MockExtractionLLM().ainvoke
        mock_llm_instance.with_structured_output.return_value = mock_extraction_llm

        # Flow 1: New Session
        print("\nFlow 1: New Session Test")
        req = {"message": "I have paneer and tomato"}
        response = client.post("/api/v1/chat", json=req)
        assert response.status_code == 200
        data = response.json()["data"]

        session_id = data["session_id"]
        assert session_id is not None
        assert uuid.UUID(session_id) in session_repo.sessions
        print(f"[OK] New session created: {session_id}")

        # Flow 2: Parsed Entities Persistence
        print("\nFlow 2: Parsed Entities Persistence")
        user_msgs = [m for m in message_repo.messages if m.role == "user" and str(m.session_id) == session_id]
        assert len(user_msgs) == 1
        entities = user_msgs[0].parsed_entities
        print(f"Entities extracted: {entities}")
        assert "Paneer" in entities["ingredients"]
        assert "Tomato" in entities["ingredients"]
        print(f"[OK] Parsed entities correctly persisted: {entities}")

        # Flow 3: Structured Context Retention (Follow-up)
        print("\nFlow 3: Structured Context Retention")
        req2 = {"session_id": session_id, "message": "Give me a 3 day meal plan"}
        response2 = client.post("/api/v1/chat", json=req2)
        assert response2.status_code == 200
        data2 = response2.json()["data"]

        assert data2["intent_detected"] == IntentType.GENERATE_MEAL_PLAN
        assert data2["metadata"]["extracted_days"] == 3
        # Check if the context was passed (paneer, tomato should be in parsed_ingredients)
        assert "Paneer" in data2["metadata"]["parsed_ingredients"]
        assert "Tomato" in data2["metadata"]["parsed_ingredients"]
        print(f"[OK] Context successfully merged into follow-up intent: {data2['metadata']['parsed_ingredients']}")

        # Flow 4: Context Override Test
        print("\nFlow 4: Context Override Test")
        req3 = {"session_id": session_id, "message": "I want chicken recipes"}
        response3 = client.post("/api/v1/chat", json=req3)
        assert response3.status_code == 200
        data3 = response3.json()["data"]

        assert data3["intent_detected"] == IntentType.RECOMMEND_RECIPES
        ingredients = data3["metadata"]["parsed_ingredients"]
        assert "Chicken" in ingredients
        assert "Paneer" not in ingredients
        assert "Tomato" not in ingredients
        print(f"[OK] Context Override Test passed! {ingredients}")

        print("\nAll Phase 10 tests PASSED!")

if __name__ == "__main__":
    run_tests()

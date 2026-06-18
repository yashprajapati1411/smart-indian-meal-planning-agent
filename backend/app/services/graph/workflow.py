from langgraph.graph import StateGraph, END
from app.services.graph.state import GraphState
from app.services.graph.nodes import GraphNodes
from app.schemas.conversation import IntentType

def route_intent(state: GraphState) -> str:
    """Conditional edge routing based on intent."""
    intent = state.get("intent", IntentType.UNKNOWN)
    if intent == IntentType.RECOMMEND_RECIPES:
        return "recommendation_node"
    elif intent == IntentType.GENERATE_MEAL_PLAN:
        return "meal_planner_node"
    # Reserved for Phase 11:
    # elif intent == IntentType.RECIPE_QNA:
    #     return "vector_retrieval_node"
    else:
        return "response_generator_node"

def compile_graph():
    """Compiles the LangGraph state graph."""
    graph_nodes = GraphNodes()
    workflow = StateGraph(GraphState)
    
    # Add Nodes
    workflow.add_node("load_session_state", graph_nodes.load_session_state_node)
    workflow.add_node("intent_and_entity", graph_nodes.intent_and_entity_node)
    workflow.add_node("recommendation_node", graph_nodes.recommendation_node)
    workflow.add_node("meal_planner_node", graph_nodes.meal_planner_node)
    workflow.add_node("response_generator_node", graph_nodes.response_generator_node)
    workflow.add_node("save_conversation_node", graph_nodes.save_conversation_node)
    
    # Define Edges
    workflow.set_entry_point("load_session_state")
    workflow.add_edge("load_session_state", "intent_and_entity")
    
    workflow.add_conditional_edges(
        "intent_and_entity",
        route_intent,
        {
            "recommendation_node": "recommendation_node",
            "meal_planner_node": "meal_planner_node",
            "response_generator_node": "response_generator_node"
        }
    )
    
    workflow.add_edge("recommendation_node", "response_generator_node")
    workflow.add_edge("meal_planner_node", "response_generator_node")
    workflow.add_edge("response_generator_node", "save_conversation_node")
    workflow.add_edge("save_conversation_node", END)
    
    return workflow.compile()

# Globally compiled graph instance
compiled_conversational_graph = compile_graph()

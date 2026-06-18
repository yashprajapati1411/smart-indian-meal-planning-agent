from langgraph.graph import StateGraph, END
from app.services.graph.state import GraphState
from app.services.graph.nodes import GraphNodes
from app.schemas.conversation import IntentType
from typing import List

def route_intent(state: GraphState) -> List[str]:
    """Conditional edge routing based on intent. Supports fanning out into parallel nodes."""
    intent = state.get("intent", IntentType.UNKNOWN)
    if intent in (IntentType.RECOMMEND_RECIPES, IntentType.RECIPE_QNA):
        return ["database_retrieval_node", "vector_retrieval_node"]
    elif intent == IntentType.GENERATE_MEAL_PLAN:
        return ["meal_planner_node"]
    else:
        return ["response_generator_node"]

def compile_graph():
    """Compiles the LangGraph state graph."""
    graph_nodes = GraphNodes()
    workflow = StateGraph(GraphState)
    
    # Add Nodes
    workflow.add_node("load_session_state", graph_nodes.load_session_state_node)
    workflow.add_node("intent_and_entity", graph_nodes.intent_and_entity_node)
    workflow.add_node("database_retrieval_node", graph_nodes.database_retrieval_node)
    workflow.add_node("vector_retrieval_node", graph_nodes.vector_retrieval_node)
    workflow.add_node("candidate_merge_node", graph_nodes.candidate_merge_node)
    workflow.add_node("candidate_normalization_node", graph_nodes.candidate_normalization_node)
    workflow.add_node("ranking_node", graph_nodes.ranking_node)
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
            "database_retrieval_node": "database_retrieval_node",
            "vector_retrieval_node": "vector_retrieval_node",
            "meal_planner_node": "meal_planner_node",
            "response_generator_node": "response_generator_node"
        }
    )
    
    # Fan-in edges from parallel retrieval to merge node
    workflow.add_edge("database_retrieval_node", "candidate_merge_node")
    workflow.add_edge("vector_retrieval_node", "candidate_merge_node")
    
    # Flow from merge -> normalization -> ranking -> response generator
    workflow.add_edge("candidate_merge_node", "candidate_normalization_node")
    workflow.add_edge("candidate_normalization_node", "ranking_node")
    workflow.add_edge("ranking_node", "response_generator_node")
    
    # Flow from meal planner -> response generator
    workflow.add_edge("meal_planner_node", "response_generator_node")
    
    # Save conversation and end
    workflow.add_edge("response_generator_node", "save_conversation_node")
    workflow.add_edge("save_conversation_node", END)
    
    return workflow.compile()

# Globally compiled graph instance
compiled_conversational_graph = compile_graph()

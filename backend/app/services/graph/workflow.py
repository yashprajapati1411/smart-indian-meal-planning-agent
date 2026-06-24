from langgraph.graph import StateGraph, END
from app.services.graph.state import GraphState
from app.services.graph.nodes import GraphNodes

def route_agent_decision(state: GraphState) -> str:
    """Conditional routing based on AgentDecision."""
    decision = state.get("agent_decision", "RESPOND")
    if decision == "CALL_TOOL":
        return "tool_execution_node"
    else:
        return "response_generator_node"

def compile_graph():
    """Compiles the LangGraph state graph for Agentic RAG."""
    graph_nodes = GraphNodes()
    workflow = StateGraph(GraphState)

    # Add Nodes
    workflow.add_node("load_session_state", graph_nodes.load_session_state_node)
    workflow.add_node("agent_node", graph_nodes.agent_node)
    workflow.add_node("tool_execution_node", graph_nodes.tool_execution_node)
    workflow.add_node("response_generator_node", graph_nodes.response_generator_node)
    workflow.add_node("save_conversation_node", graph_nodes.save_conversation_node)

    # Define Edges
    workflow.set_entry_point("load_session_state")
    workflow.add_edge("load_session_state", "agent_node")

    workflow.add_conditional_edges(
        "agent_node",
        route_agent_decision,
        {
            "tool_execution_node": "tool_execution_node",
            "response_generator_node": "response_generator_node"
        }
    )

    # Unconditional loop back from tools to agent
    workflow.add_edge("tool_execution_node", "agent_node")

    # Flow from response generator -> save -> end
    workflow.add_edge("response_generator_node", "save_conversation_node")
    workflow.add_edge("save_conversation_node", END)

    return workflow.compile()

# Globally compiled graph instance
compiled_conversational_graph = compile_graph()

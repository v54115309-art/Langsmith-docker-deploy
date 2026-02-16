import os
import json
import time
from typing import Annotated, List, Dict, Any, Union, Optional
from typing_extensions import TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langsmith import traceable
from dotenv import load_dotenv

load_dotenv()

# ==========================================
# 1. STATE DEFINITION
# ==========================================

class AgentState(TypedDict):
    """The state of the productivity intelligence agent."""
    task_type: str  # 'gmail', 'docs', 'sheets', 'slides', 'search'
    user_context: Dict[str, Any]
    draft_content: str
    verification_results: Dict[str, Any]
    human_feedback: Optional[str]
    status: str  # 'drafting', 'verifying', 'awaiting_review', 'approved', 'finalizing'
    iterations: int
    final_delivery: Optional[str]

# ==========================================
# 2. SPECIALIZED PROMPT TEMPLATES
# ==========================================

PROMPT_TEMPLATES = {
    "gmail": """
    Task: Draft a professional sales email (Help Me Write).
    Context: {context}
    Goal: Create a warm, professional follow-up or cold reach-out for ZenithSteel.
    """,
    "docs": """
    Task: Create a document summary or draft (Summaries/Drafting).
    Context: {context}
    Goal: Summarize complex meeting notes or draft a project proposal structure.
    """,
    "sheets": """
    Task: Perform sales data analysis (Analysis/Insights).
    Context: {context}
    Goal: Extract 3 key profit/revenue insights from the provided sales data.
    """,
    "slides": """
    Task: Create a presentation deck draft (Deck Draft/Images).
    Context: {context}
    Goal: Outline 5 slides for a client presentation including suggested image prompts.
    """,
    "search": """
    Task: Perform a deep product/client search (Google AI Search).
    Context: {context}
    Goal: Find specific technical specs or client history across internal knowledge.
    """
}

# ==========================================
# 3. NODES (Logic)
# ==========================================

model = ChatGoogleGenerativeAI(model="gemini-pro-latest", temperature=0)

@traceable(name="Specialized_Drafting_Agent")
def draft_node(state: AgentState):
    """Generates the initial draft based on specialized task type."""
    task = state['task_type'].lower()
    print(f"--- 🤖 AGENT: {task.upper()} IS DRAFTING ---")
    
    # Load knowledge base for technical groundedness
    kb_path = os.path.join(os.path.dirname(__file__), "data", "product_knowledge_base.json")
    kb_sample = ""
    try:
        with open(kb_path, "r") as f:
            kb_sample = json.dumps(json.load(f)[:5])
    except:
        kb_sample = "No knowledge base found."

    base_prompt = PROMPT_TEMPLATES.get(task, PROMPT_TEMPLATES["gmail"])
    
    full_prompt = f"""
    You are ZenithSteel's Specialized AI Agent.
    {base_prompt.format(context=json.dumps(state['user_context']))}
    
    Reference Knowledge: {kb_sample}
    Previous Human Feedback: {state.get('human_feedback', 'None')}
    
    Requirements:
    1. Professional B2B steel industry tone.
    2. Cite technical specs correctly (e.g. Fe 550D features).
    3. Formatting must be ready for {task} integration.
    
    Generate the output below:
    """
    
    response = model.invoke([HumanMessage(content=full_prompt)])
    
    return {
        "draft_content": response.content,
        "status": "verifying",
        "iterations": state.get("iterations", 0) + 1
    }

@traceable(name="Verification_Guardrails")
def verify_node(state: AgentState):
    """Automated accuracy checks (Specs, Pricing, Tone)."""
    print("--- 🛡️ GUARDRAIL: RUNNING VERIFICATION ---")
    content = str(state["draft_content"])
    kb_path = os.path.join(os.path.dirname(__file__), "data", "product_knowledge_base.json")
    
    kb_data = []
    try:
        with open(kb_path, "r") as f:
            kb_data = json.load(f)
    except:
        pass
        
    issues = []
    
    # Check 1: Technical Specifics (e.g., Fe 550D)
    if "550" in content:
        spec = next((i for i in kb_data if i.get("grade") == "Fe 550D"), None)
        if spec and str(spec.get("yield_strength_min_mpa")) not in content:
            issues.append(f"Spec mismatch: Fe 550D requires {spec.get('yield_strength_min_mpa')} MPa mention.")

    # Check 2: Pricing Logic
    if "price" in content.lower():
        price_item = next((i for i in kb_data if i.get("data_type") == "price_list"), None)
        if price_item and str(price_item.get("price_per_mt_inr")) not in content:
            issues.append(f"Pricing alert: Draft doesn't match current rate of ₹{price_item.get('price_per_mt_inr')}.")

    return {
        "verification_results": {"issues": issues, "passed": len(issues) == 0},
        "status": "awaiting_review"
    }

def human_review_node(state: AgentState):
    """HITL Placeholder: This node is where the system pauses via interrupt."""
    print("--- 👔 HUMAN: REVIEWING DRAFT ---")
    if state.get("human_feedback") == "APPROVED":
        return {"status": "approved"}
    return {"status": "re-drafting"}

@traceable(name="Final_Output")
def finalize_node(state: AgentState):
    """The final layer: Delivering to clients/workspace."""
    print(f"--- 🏁 FINALIZING: SENDING TO {state['task_type'].upper()} ---")
    task = state['task_type'].lower()
    
    # Mocking Workspace API Calls
    deliverables = {
        "gmail": "Email Draft Created in Sales Manager's Inbox.",
        "docs": "Summary Report uploaded to Project Folder.",
        "sheets": "Insights table appended to Q3 Sales Tracker.",
        "slides": "Slide outline generated in Marketing Temp.",
        "search": "Consolidated Brief saved to Research Hub."
    }
    
    return {"status": "completed", "final_delivery": deliverables.get(task, "Content Ready.")}

# ==========================================
# 4. GRAPH ORCHESTRATION
# ==========================================

def route_next(state: AgentState):
    """Logic to decide if we repeat drafting or finalize."""
    if state["status"] == "approved":
        return "finalize"
    return "draft"

workflow = StateGraph(AgentState)

# Add Nodes
workflow.add_node("draft", draft_node)
workflow.add_node("verify", verify_node)
workflow.add_node("human_review", human_review_node)
workflow.add_node("finalize", finalize_node)

# Set Edges
workflow.add_edge(START, "draft")
workflow.add_edge("draft", "verify")
workflow.add_edge("verify", "human_review")
workflow.add_conditional_edges("human_review", route_next)
workflow.add_edge("finalize", END)

# Compile with Checkpointer and Interrupt
memory = MemorySaver()
app = workflow.compile(checkpointer=memory, interrupt_before=["human_review"])

# ==========================================
# 5. EXECUTION & DEMO
# ==========================================

def run_sales_productivity_stack(task_type: str, context: Dict[str, Any]):
    config = {"configurable": {"thread_id": f"task_{int(time.time())}"}}
    
    initial_state = {
        "task_type": task_type,
        "user_context": context,
        "iterations": 0,
        "status": "started"
    }
    
    print(f"🌟 [START] Launching {task_type.upper()} Agent Flow...")
    for event in app.stream(initial_state, config):
        print(f"Progress: Completed node {list(event.keys())}")
            
    print("\n✋ SYSTEM PAUSE: Human Review Required.")
    state = app.get_state(config).values
    print(f"\n--- DRAFT PREVIEW ---\n{state['draft_content'][:300]}...\n")
    if not state['verification_results']['passed']:
        print(f"⚠️ GUARDRAIL WARNINGS: {state['verification_results']['issues']}")

    # Simulate Human Correction
    feedback = "Add a more aggressive discount for bulk orders over 50MT."
    print(f"\n✍️ HUMAN INPUT: '{feedback}'")
    app.update_state(config, {"human_feedback": feedback, "status": "reviewed"})
    
    print("\n🔄 Resuming flow with corrections...")
    for event in app.stream(None, config):
        print(f"Progress: Completed node {list(event.keys())}")
    
    print("\n✅ FINAL APPROVAL: Agent content is verified.")
    app.update_state(config, {"human_feedback": "APPROVED", "status": "approved"})
    
    print("\n🚢 Executing Final Delivery...")
    for event in app.stream(None, config):
        print(f"Progress: Completed node {list(event.keys())}")

    final_state = app.get_state(config).values
    print(f"\n🏁 SUCCESS: {final_state['final_delivery']}")

if __name__ == "__main__":
    # Example: Gmail Follow-up
    run_sales_productivity_stack("gmail", {
        "client": "Mahindra Infra",
        "need": "200MT Fe 550D",
        "meeting_date": "Oct 12",
        "rep": "Ananya"
    })

import os
import json
import time
from typing import List, Dict, Any
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langsmith import traceable, Client

# ==========================================
# 1. SETUP & CONFIGURATION
# ==========================================

# Load environment variables from .env
load_dotenv()

# Initialize LangSmith Client
ls_key = os.getenv("LANGCHAIN_API_KEY")
if ls_key and ls_key.startswith("lsv2_pt_"):
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    print("✅ LangSmith Tracing: ENABLED")
else:
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    print("⚠️ LangSmith Tracing: DISABLED (Check API Key)")

ls_client = Client() if os.getenv("LANGCHAIN_TRACING_V2") == "true" else None

# FastAPI App
app = FastAPI(title="Zenbot API")

# ==========================================
# 2. DATA LAYER (Retrieval)
# ==========================================

# Global knowledge base cache
_kb_cache = None

def load_knowledge_base():
    global _kb_cache
    if _kb_cache is None:
        base_path = os.path.join(os.path.dirname(__file__), "data", "product_knowledge_base.json")
        with open(base_path, "r") as f:
            _kb_cache = json.load(f)
    return _kb_cache

@traceable(name="Knowledge_Retrieval")
def retrieve_docs(query: str) -> str:
    kb = load_knowledge_base()
    relevant_info = []
    query_lower = query.lower()
    
    for item in kb:
        # Check technical specs (handle missing keys gracefully)
        grade = item.get("grade", "").lower()
        category = item.get("category", "").lower()
        
        if (grade and grade in query_lower) or (category and category in query_lower):
            relevant_info.append(json.dumps(item))
            
        # Check pricing data
        data_type = item.get("data_type", "").lower()
        if data_type and "price" in query_lower:
            relevant_info.append(json.dumps(item))
            
    return "\n".join(relevant_info) if relevant_info else "No specific data found in knowledge base."

# ==========================================
# 3. PIPELINE SETUP
# ==========================================

prompt_template = """
You are ZenithSteel AI (ZenBot), a professional technical assistant.
Use the following retrieved context to answer the user query accurately.
If the answer is not in the context, state that you don't know and suggest escalating to a human agent.

Context:
{context}

Question: {question}

Answer:
"""

def get_zenbot_chain():
    model = ChatGoogleGenerativeAI(model="gemini-pro-latest", temperature=0)
    prompt = ChatPromptTemplate.from_template(prompt_template)
    
    chain = (
        {"context": retrieve_docs, "question": RunnablePassthrough()}
        | prompt
        | model
        | StrOutputParser()
    )
    
    return chain

# Global chain instance
zenbot_chain = get_zenbot_chain()

# ==========================================
# 4. API ENDPOINTS
# ==========================================

@app.post("/query")
async def handle_query(request: Request):
    try:
        data = await request.json()
        user_message = data.get("message", "")
        
        if not user_message:
            return JSONResponse(content={"error": "Message is empty"}, status_code=400)
        
        start_time = time.time()
        # Tracing is handled by LangChain integration and traceable decorator
        response = zenbot_chain.invoke(user_message)
        latency = time.time() - start_time
        
        return {"response": response, "latency": latency}
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)



# ==========================================
# 5. SERVER RUNNER
# ==========================================

# --- Productivity Intelligence Endpoints ---

from productivity_intelligence import app as productivity_graph

@app.post("/productivity/init")
async def init_productivity(data: dict):
    """Initializes a new productivity task thread."""
    thread_id = f"ui_{int(time.time())}"
    config = {"configurable": {"thread_id": thread_id}}
    
    initial_state = {
        "task_type": data.get("tool", "gmail"),
        "user_context": data.get("context", {}),
        "iterations": 0,
        "status": "started"
    }
    
    # Run until interrupt
    for _ in productivity_graph.stream(initial_state, config):
        pass # Wait for interrupt at human_review
        
    state = productivity_graph.get_state(config).values
    return {"thread_id": thread_id, "state": state}

@app.post("/productivity/action")
async def productivity_action(data: dict):
    """Handles feedback or approval actions in the HITL flow."""
    thread_id = data.get("thread_id")
    action = data.get("action")
    config = {"configurable": {"thread_id": thread_id}}
    
    if action == "feedback":
        productivity_graph.update_state(config, {
            "human_feedback": data.get("feedback"), 
            "status": "reviewed"
        })
        # Resume flow
        for _ in productivity_graph.stream(None, config):
            pass # Continues until next interrupt
        
        state = productivity_graph.get_state(config).values
        return {"state": state}
        
    elif action == "approve":
        productivity_graph.update_state(config, {
            "human_feedback": "APPROVED", 
            "status": "approved"
        })
        # Resume flow to finalize
        for _ in productivity_graph.stream(None, config):
            pass
            
        state = productivity_graph.get_state(config).values
        return {"delivery_msg": state.get("final_delivery", "Task Completed")}

    return {"error": "Invalid action"}

# Serve static files for the frontend (Must be after all API routes)
app.mount("/", StaticFiles(directory="public", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    print("🚀 Zenbot Web Interface starting on http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)

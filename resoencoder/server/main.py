
import sys
import os
import io
from contextlib import asynccontextmanager

# Force UTF-8 for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from fastapi import FastAPI, UploadFile, File, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

# Add parent directory to path to import resoencoder
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resoencoder.core.engine import create_resonance_engine, ResonanceEngine

# Global Engine Instance
engine: Optional[ResonanceEngine] = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Life-span event handler to load the heavy ML models on startup.
    Uses the factory function for consistent 768d Nomic configuration.
    """
    global engine
    print("🚀 Initializing Resonance Engine (Web Backend)...")
    engine = create_resonance_engine()
    print("✨ Engine Ready — 768d Nomic Embedding Active")
    yield
    print("🛑 Shutting down Resonance Engine...")
    engine = None

app = FastAPI(
    title="Resonance Engine API",
    description="API for the Cognitive Resonance Engine",
    version="2.0.0",
    lifespan=lifespan
)

# --- JULES AUTH ---
JULES_API_KEY = os.getenv("JULES_API_KEY", "")

async def verify_jules_token(x_jules_token: Optional[str] = Header(None)):
    """Security dependency for system-level operations."""
    if not JULES_API_KEY:
        return # Skip if not configured in environment
    if x_jules_token != JULES_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid Resonance Authentication")

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================================
# Request/Response Models
# =============================================================================

class ContentResponse(BaseModel):
    id: int
    message: str
    node_data: Dict[str, Any]

class IngestRequest(BaseModel):
    text: str
    content_type: str = "theory"
    title: str = ""

class MasteryUpdateRequest(BaseModel):
    student_id: str
    node_id: str
    score: float

class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = None

# =============================================================================
# Health & Status
# =============================================================================

@app.get("/")
async def root():
    """Health check with engine status and graph stats."""
    if not engine:
        return {"status": "online", "engine": "inactive", "nodes": 0, "edges": 0}
    
    G = engine.graph.graph
    return {
        "status": "online",
        "engine": "active",
        "model": engine.text_model_name,
        "embedding_dim": engine.encoder.embedding_dim,
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "band_anchors": engine.band_anchors is not None
    }

# =============================================================================
# Content Ingestion
# =============================================================================

@app.post("/upload", response_model=ContentResponse)
async def upload_content(
    file: UploadFile = File(...), 
    content_type: str = "theory"
):
    """Upload a text file and process it into the graph."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        content_bytes = await file.read()
        text_content = content_bytes.decode("utf-8")
        
        metadata = {"filename": file.filename}
        result = engine.process_educational_content(
            content=text_content,
            content_type=content_type,
            metadata=metadata
        )
        
        return {
            "id": result['node_id'],
            "message": "Content processed successfully",
            "node_data": {
                "type": content_type,
                "filename": file.filename
            }
        }
        
    except Exception as e:
        print(f"Error processing content: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest", dependencies=[Depends(verify_jules_token)])
async def ingest_text(request: IngestRequest):
    """
    Ingest raw text content into the graph (no file upload needed).
    This is what the Teacher Dashboard uses for pasting content directly.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        metadata = {"title": request.title} if request.title else {}
        result = engine.process_educational_content(
            content=request.text,
            content_type=request.content_type,
            metadata=metadata
        )
        
        return {
            "success": True,
            "node_id": result['node_id'],
            "message": f"Content ingested as {request.content_type}",
            "title": request.title or f"Node {result['node_id']}"
        }
    except Exception as e:
        print(f"Error ingesting content: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Graph & Visualization
# =============================================================================

@app.get("/graph")
async def get_graph():
    """
    Return the entire graph structure for react-force-graph-3d.
    Returns a demo structure if the graph is empty.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    G = engine.graph.graph
    
    nodes = []
    links = []
    
    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        content_type = node_attr.get('type', 'theory')
        
        group_map = {'theory': 1, 'exercise': 2, 'code': 3, 'example': 4}
        group = group_map.get(content_type, 1)
        
        # Extract band info if available
        band = node_attr.get('metadata', {}).get('resonance_band', 'unknown')
        
        nodes.append({
            "id": int(node_id),
            "type": content_type,
            "group": group,
            "val": 15,
            "label": node_attr.get('metadata', {}).get('filename',
                     node_attr.get('metadata', {}).get('title', f"Node {node_id}")),
            "band": band
        })
        
    for u, v, data in G.edges(data=True):
        links.append({
            "source": int(u),
            "target": int(v),
            "value": float(data.get('weight', 0.5))
        })
    
    return {"nodes": nodes, "links": links}

# =============================================================================
# Pedagogical Content Generation
# =============================================================================

@app.get("/quiz/{node_id}")
async def get_quiz(node_id: int, num_questions: int = 5):
    """Generate a quiz for a specific content node."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        quiz_data = engine.generate_quiz(node_id, num_questions=num_questions)
        return quiz_data
    except Exception as e:
        # Graceful fallback: return empty quiz instead of 500
        print(f"Quiz generation failed for node {node_id}: {e}")
        return {
            "questions": [],
            "material_title": f"Node {node_id}",
            "error": str(e)
        }

@app.get("/qcm/{node_id}")
async def get_qcm(node_id: int):
    """Alias for quiz endpoint specifically for Multiple Choice Questions."""
    return await get_quiz(node_id, num_questions=5)

@app.get("/exercises/{node_id}")
async def get_exercises(node_id: int, num_exercises: int = 3):
    """Generate exercises for a specific content node."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        exercises = engine.generate_exercises(node_id, num_exercises=num_exercises)
        return {"id": node_id, "exercises": exercises}
    except Exception as e:
        print(f"Exercise generation failed for node {node_id}: {e}")
        return {"id": node_id, "exercises": [], "error": str(e)}

@app.get("/insights/{node_id}")
async def get_node_insights(node_id: int):
    """Return detailed insights for a specific node (Frequency Analysis, Summary, etc.)."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        node_data = engine.graph.get_node(node_id)
        if not node_data:
            return {
                "id": node_id,
                "label": f"Node {node_id}",
                "message": "Node not found in graph."
            }
            
        signature = node_data.get('signature')
        if not signature:
            return {
                "id": node_id,
                "label": node_data.get('metadata', {}).get('filename', f"Node {node_id}"),
                "message": "Resonance signature not found for this node."
            }
            
        # Analyze frequency profile
        analysis = engine.encoder.frequency_analyzer.analyze_educational_profile(
            signature['frequency_profile']
        )
        
        # Generate summary
        summary_result = engine.generate_summary(node_id, num_sentences=3)
        
        return {
            "id": node_id,
            "filename": signature.get('metadata', {}).get('filename', "Unknown"),
            "type": signature.get('type', 'theory'),
            "analysis": analysis,
            "summary": summary_result.get('summary', ''),
            "frequency_profile": signature['frequency_profile'].tolist()
        }
    except Exception as e:
        print(f"Error getting insights: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Cognitive Band Classification
# =============================================================================

@app.post("/classify")
async def classify_text(request: Dict[str, str]):
    """Classify text into a cognitive band using zero-shot anchors."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    text = request.get("text", "")
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")
    
    try:
        result = engine.classify_band(text)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Agentic Chat (Resonance Oracle)
# =============================================================================

@app.post("/chat")
async def chat(request: ChatRequest):
    """
    Agentic chat endpoint for pedagogical reasoning.
    engine.chat() is already async.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    if not request.message:
        raise HTTPException(status_code=400, detail="Message is required")
        
    try:
        response = await engine.chat(request.message, student_id=request.user_id)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Student Mastery & Roadmap
# =============================================================================

@app.post("/mastery/update", dependencies=[Depends(verify_jules_token)])
async def update_mastery(request: MasteryUpdateRequest):
    """
    Update a student's mastery score for a concept node.
    Called by the Student Quiz after "Establish Sync" (correct answer).
    Algorithm: New Mastery = (Old * 0.7) + (Score * 0.3)
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        result = engine.mastery.update_student_progress(
            student_id=request.student_id,
            node_id=request.node_id,
            resonance_score=request.score
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/mastery/{student_id}")
async def get_mastery(student_id: str):
    """Fetch all mastered concepts for a student to build a visual roadmap."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        result = engine.mastery.get_student_roadmap(student_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/roadmap/{student_id}")
async def get_roadmap(student_id: str):
    """Fetch a personalized learning roadmap for a student. engine.get_student_roadmap() is async."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
        
    try:
        response = await engine.get_student_roadmap(student_id)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# Student Analysis
# =============================================================================

@app.post("/analyze/understanding")
async def analyze_understanding(request: Dict[str, Any]):
    """Analyze a student's understanding of a concept based on their answer."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    student_answer = request.get("answer", "")
    node_id = request.get("node_id", 0)
    context = request.get("context", "")
    
    if not student_answer:
        raise HTTPException(status_code=400, detail="Answer is required")
    
    try:
        result = engine.analyze_student_understanding(
            student_answer=student_answer,
            context_node_id=node_id,
            context_text=context
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    # Hot reload enabled for dev
    uvicorn.run("resoencoder.server.main:app", host="0.0.0.0", port=8000, reload=True)

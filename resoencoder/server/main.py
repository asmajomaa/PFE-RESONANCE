
import sys
import os
import io
from contextlib import asynccontextmanager

# Force UTF-8 for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

# Add parent directory to path to import resoencoder
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resoencoder.core.engine import ResonanceEngine

# Global Engine Instance
engine: Optional[ResonanceEngine] = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Life-span event handler to load the heavy ML models on startup.
    This prevents reloading the model for every request.
    """
    global engine
    print("🚀 Initializing Resonance Engine (Web Backend)...")
    # Upgraded to 128 bands with mHC (Manifold-Constrained) stabilization
    engine = ResonanceEngine(frequency_dim=128)
    print("✨ mHC Manifold Stabilization Active")
    yield
    print("🛑 Shutting down Resonance Engine...")
    engine = None

app = FastAPI(
    title="Resonance Engine API",
    description="API for the Cognitive Resonance Engine",
    version="1.0.0",
    lifespan=lifespan
)

# CORS Configuration
# Allow all origins for development (NotebookLM frontend will run on localhost:3000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ContentResponse(BaseModel):
    id: int
    message: str
    node_data: Dict[str, Any]

@app.get("/")
async def root():
    return {"status": "online", "engine": "active" if engine else "inactive"}

@app.post("/upload", response_model=ContentResponse)
async def upload_content(
    file: UploadFile = File(...), 
    content_type: str = "theory"
):
    """
    Upload a text file (or read raw text) and process it into the graph.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Read content
        content_bytes = await file.read()
        text_content = content_bytes.decode("utf-8")
        
        # Process via Engine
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

@app.get("/graph")
async def get_graph():
    """
    Return the entire graph structure for visualization.
    Format is compatible with react-force-graph.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    # We need to extract data from the NetworkX graph
    # This is a simplified extraction
    G = engine.graph.graph
    
    nodes = []
    links = []
    
    # Unique nodes by label/filename to avoid clutter in the sidebar
    # (Though we keep all in the graph for structure)
    seen_labels = set()
    for node_id in G.nodes():
        node_attr = G.nodes[node_id]
        content_type = node_attr.get('type', 'theory')
        
        # Mapping types to groups for coloring in the 3D field
        group_map = {'theory': 1, 'exercise': 2, 'code': 3, 'example': 4}
        group = group_map.get(content_type, 1)
        
        nodes.append({
            "id": int(node_id),
            "type": content_type,
            "group": group,
            "val": 15, # Attraction weight/visual size
            "label": node_attr.get('metadata', {}).get('filename', f"Node {node_id}"),
        })
        
    for u, v, data in G.edges(data=True):
        links.append({
            "source": int(u),
            "target": int(v),
            "value": float(data.get('weight', 0.5))
        })
        
    return {"nodes": nodes, "links": links}

@app.get("/quiz/{node_id}")
async def get_quiz(node_id: int):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        quiz = engine.tuner.generate_quiz(node_id)
        return {"id": node_id, "quiz": quiz}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/qcm/{node_id}")
async def get_qcm(node_id: int):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        qcm = engine.tuner.generate_qcm(node_id)
        return {"id": node_id, "qcm": qcm}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/exercises/{node_id}")
async def get_exercises(node_id: int):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        exercises = engine.tuner.generate_exercises(node_id)
        return {"id": node_id, "exercises": exercises}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/insights/{node_id}")
async def get_node_insights(node_id: int):
    """
    Return detailed insights for a specific node (Frequency Analysis, Summary, etc.)
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Get node data from graph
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
        
        # Generate a quick summary via tuner
        summary = engine.tuner.generate_summary(node_id, num_sentences=3)
        
        return {
            "id": node_id,
            "filename": signature.get('metadata', {}).get('filename', "Unknown"),
            "type": signature.get('type', 'theory'),
            "analysis": analysis,
            "summary": summary,
            "frequency_profile": signature['frequency_profile'].tolist()
        }
    except Exception as e:
        print(f"Error getting insights: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    # Hot reload enabled for dev
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

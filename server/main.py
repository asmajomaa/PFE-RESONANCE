
import sys
import os
import io
from contextlib import asynccontextmanager

# Force UTF-8 for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import timedelta

import auth # Import our new auth module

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
    # use_supabase=True is now default, but explicitly setting it for clarity
    engine = ResonanceEngine(frequency_dim=128, use_supabase=True)
    print("✨ mHC Manifold Stabilization Active")
    if engine.supabase_db:
        print("☁️  Supabase Cloud Persistence Active")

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

# Security Context
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user = auth.get_user_from_token(token)
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: auth.User = Depends(get_current_user)):
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user

async def check_teacher_role(current_user: auth.User = Depends(get_current_active_user)):
    if current_user.role != "teacher":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges"
        )
    return current_user

@app.post("/token", response_model=auth.Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    try:
        # Step 1: Sign in with Supabase
        res = auth.supabase.auth.sign_in_with_password({
            "email": form_data.username,
            "password": form_data.password
        })
        
        if not res.session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
            
        return {
            "access_token": res.session.access_token,
            "token_type": "bearer"
        }
    except Exception as e:
        print(f"Login error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

@app.get("/users/me", response_model=auth.User)
async def read_users_me(current_user: auth.User = Depends(get_current_active_user)):
    return current_user

@app.get("/")
async def root():
    return {"status": "online", "engine": "active" if engine else "inactive"}

@app.post("/upload", response_model=ContentResponse)
async def upload_content(
    file: UploadFile = File(...), 
    content_type: str = "theory",
    current_user: auth.User = Depends(check_teacher_role)
):
    """
    Upload a text file (or read raw text) and process it into the graph.
    """
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    try:
        # Read content
        content_bytes = await file.read()
        try:
            text_content = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            # Fallback to latin-1 if utf-8 fails
            text_content = content_bytes.decode("latin-1")
        
        # Ensure we have some text
        if not text_content.strip():
            raise HTTPException(status_code=400, detail="The uploaded file is empty or not a valid text file.")
        
        # Process via Engine
        metadata = {"filename": file.filename}
        result = engine.process_educational_content(
            content=text_content,
            content_type=content_type,
            metadata=metadata
        )
        
        if not result.get('success'):
            error_msg = result.get('error', 'Unknown engine error')
            print(f"Engine failure: {error_msg}")
            raise HTTPException(status_code=500, detail=f"Engine failure: {error_msg}")
            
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
async def get_graph(current_user: auth.User = Depends(get_current_active_user)):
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
async def get_quiz(node_id: int, current_user: auth.User = Depends(get_current_active_user)):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        quiz = engine.tuner.generate_quiz(node_id)
        return {"id": node_id, "quiz": quiz}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/qcm/{node_id}")
async def get_qcm(node_id: int, current_user: auth.User = Depends(get_current_active_user)):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        qcm = engine.tuner.generate_qcm(node_id)
        return {"id": node_id, "qcm": qcm}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/exercises/{node_id}")
async def get_exercises(node_id: int, current_user: auth.User = Depends(get_current_active_user)):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    try:
        exercises = engine.tuner.generate_exercises(node_id)
        return {"id": node_id, "exercises": exercises}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/insights/{node_id}")
async def get_node_insights(node_id: int, current_user: auth.User = Depends(get_current_active_user)):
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

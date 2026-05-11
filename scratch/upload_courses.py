"""
Upload all downloaded ML course PDFs to the Resonance Engine backend.
Sends raw PDF files to the upgraded /upload endpoint for server-side processing.
"""
import os
import sys
import glob
import asyncio
import httpx
from pathlib import Path

API_URL = "http://localhost:8000"
COURSES_DIR = Path(__file__).parent / "drive_courses"

async def upload_file(client: httpx.AsyncClient, filepath: str, content_type: str = "theory"):
    """Upload a single file to the engine."""
    filename = os.path.basename(filepath)
    
    print(f"  Uploading {filename}...")
    
    try:
        with open(filepath, "rb") as f:
            file_bytes = f.read()
            
        files = {"file": (filename, file_bytes, "application/pdf")}
        data = {"content_type": content_type}
        
        response = await client.post(
            f"{API_URL}/upload",
            files=files,
            data=data,
            timeout=300.0
        )
        if response.status_code == 200:
            result = response.json()
            print(f"  [OK] {filename} -> Node {result['id']}")
            return result
        else:
            print(f"  [ERROR] {filename} - HTTP {response.status_code}: {response.text[:200]}")
            return None
    except Exception as e:
        print(f"  [ERROR] {filename} - Exception: {e}")
        return None

async def main():
    # Find all PDFs recursively
    pdf_files = sorted(glob.glob(str(COURSES_DIR / "**" / "*.pdf"), recursive=True))
    print(f"Found {len(pdf_files)} PDF files in {COURSES_DIR}")
    
    if not pdf_files:
        print("No PDFs found! Check the download directory.")
        return
    
    print(f"\n{'='*60}")
    print("UPLOADING TO RESONANCE ENGINE")
    print(f"{'='*60}\n")
    
    results = []
    async with httpx.AsyncClient() as client:
        # Check engine health first
        try:
            health = await client.get(f"{API_URL}/", timeout=10.0)
            print(f"Engine Status: {health.json()}\n")
        except Exception as e:
            print(f"ENGINE NOT REACHABLE: {e}")
            return
        
        for pdf_path in pdf_files:
            result = await upload_file(client, pdf_path)
            if result:
                results.append(result)
    
    print(f"\n{'='*60}")
    print(f"UPLOAD COMPLETE: {len(results)}/{len(pdf_files)} files processed")
    print(f"{'='*60}\n")
    
    # Now check the graph
    async with httpx.AsyncClient() as client:
        graph_res = await client.get(f"{API_URL}/graph", timeout=30.0)
        graph = graph_res.json()
        print(f"GRAPH STATE: {len(graph['nodes'])} nodes, {len(graph['links'])} links")
        
        # Test quiz generation on the most recently added node
        if results:
            last_node_id = results[-1]['id']
            print(f"\nGenerating quiz for recently uploaded Node {last_node_id}...")
            try:
                quiz_res = await client.get(f"{API_URL}/quiz/{last_node_id}?num_questions=3", timeout=180.0)
                quiz = quiz_res.json()
                print(f"Quiz Title: {quiz.get('material_title', 'N/A')}")
                print(f"Questions generated: {len(quiz.get('questions', []))}")
                for i, q in enumerate(quiz.get('questions', [])[:3]):
                    print(f"  Q{i+1}: {q.get('question', 'N/A')[:100]}...")
            except Exception as e:
                print(f"Quiz generation failed: {e}")
            
            # Test exercises
            print(f"\nGenerating exercises for Node {last_node_id}...")
            try:
                ex_res = await client.get(f"{API_URL}/exercises/{last_node_id}", timeout=180.0)
                exercises = ex_res.json()
                print(f"Exercises: {str(exercises)[:200]}...")
            except Exception as e:
                print(f"Exercises failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())


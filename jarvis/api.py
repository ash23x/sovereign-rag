"""
JARVIS V2 — REST API
FastAPI wrapper for search, chat, stats, add, and PDF serving.

Run: uvicorn jarvis.api:app --host 0.0.0.0 --port 8500
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional
import os, sys, urllib.parse, requests as http_requests

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from jarvis.search import search as do_search, stats as get_stats
from jarvis.chat import ask as do_ask
from jarvis.cloud_chat import CLOUD_MODELS
from jarvis.config import config

app = FastAPI(
    title="JARVIS V2",
    description="Journal & Academic Research Vector Intelligence System",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5500",
        "http://localhost:5501",
        "http://localhost:5503",
        "http://localhost:8080",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5500",
        "http://127.0.0.1:5501",
        "http://127.0.0.1:5503",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SearchRequest(BaseModel):
    query: str
    n: int = 5
    mode: str = "both"
    min_similarity: Optional[float] = None

class ChatRequest(BaseModel):
    question: str
    model: Optional[str] = None
    n_chunks: int = 5
    n_papers: int = 3
    temperature: Optional[float] = None
    num_predict: Optional[int] = None
    num_ctx: Optional[int] = None

class AddRequest(BaseModel):
    pdf_path: str
    title: Optional[str] = None
    authors: Optional[str] = None
    year: Optional[str] = None
    doi: Optional[str] = None
    tags: Optional[str] = None


@app.get("/")
def root():
    return {"service": "JARVIS V2", "status": "operational"}

@app.get("/stats")
def api_stats():
    return get_stats()

@app.post("/search")
def api_search(req: SearchRequest):
    return do_search(req.query, n=req.n, mode=req.mode)

@app.get("/models")
def api_models():
    """List available models — both local Ollama and cloud Anthropic."""
    local_models = []
    try:
        r = http_requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=10)
        for m in r.json().get('models', []):
            local_models.append({
                'name': m['name'],
                'size_mb': m.get('size', 0) // 1024 // 1024,
                'tier': 'local',
            })
    except Exception as e:
        local_models.append({'name': config.CHAT_MODEL, 'error': str(e), 'tier': 'local'})
    
    # Add cloud models (always available if API key is set)
    cloud_available = bool(config.ANTHROPIC_KEY)
    cloud = []
    for cm in CLOUD_MODELS:
        cloud.append({**cm, 'available': cloud_available})
    
    return {
        'models': local_models + cloud,
        'default_local': config.CHAT_MODEL,
        'default_cloud': config.CLOUD_DEFAULT_MODEL,
        'cloud_configured': cloud_available,
    }

@app.post("/chat")
def api_chat(req: ChatRequest):
    result = do_ask(req.question, model=req.model,
                    n_chunks=req.n_chunks, n_papers=req.n_papers,
                    temperature=req.temperature,
                    num_predict=req.num_predict,
                    num_ctx=req.num_ctx)
    if result is None:
        raise HTTPException(status_code=404, detail="No relevant sources found")
    return result

@app.get("/pdf")
def serve_pdf(path: str = Query(..., description="Path to PDF file")):
    """Serve a PDF from the corpus for in-browser viewing."""
    pdf_path = urllib.parse.unquote(path)
    
    allowed = False
    for root in config.PDF_ROOTS:
        try:
            if os.path.realpath(pdf_path).startswith(os.path.realpath(root)):
                allowed = True
                break
        except Exception:
            pass
    
    if not allowed:
        raise HTTPException(status_code=403, detail="Path not in allowed PDF roots")
    if not os.path.isfile(pdf_path):
        raise HTTPException(status_code=404, detail="PDF not found")
    if not pdf_path.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Not a PDF file")
    
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=os.path.basename(pdf_path),
    )

@app.post("/add")
def api_add(req: AddRequest):
    from jarvis.add import add_paper
    success = add_paper(
        req.pdf_path, title=req.title, authors=req.authors,
        year=req.year, doi=req.doi, tags=req.tags,
    )
    if not success:
        raise HTTPException(status_code=400, detail="Failed to add paper")
    return {"status": "added", "path": req.pdf_path}

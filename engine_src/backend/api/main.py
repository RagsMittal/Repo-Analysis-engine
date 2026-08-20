from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from pathlib import Path
from typing import Dict, Any, Optional
import tempfile
import subprocess
import shutil
import urllib.parse

from backend.models.schemas import (
    RepositoryMetadata, StaticAnalysis, KnowledgeGraph, DependencyGraph, PromptPackage
)
from backend.scanner.scanner import scan_repository
from backend.analyzer.parser import StaticAnalysisEngine
from backend.graph.knowledge import build_knowledge_graph
from backend.graph.dependency import build_dependency_graph
from backend.prompts.builder import PromptBuilder

app = FastAPI(
    title="Core Repository Analysis Engine",
    description="Deterministic repository metadata scanning, static analysis, graph building, and prompt context building.",
    version="1.0.0"
)

# In-memory cache for analyzed repositories
# key: string path, value: tuple of (RepositoryMetadata, StaticAnalysis, KnowledgeGraph, DependencyGraph)
analysis_cache = {}
last_analyzed_path = None

CLONE_BASE_DIR = Path(tempfile.gettempdir()) / "repo_analysis_cache"
CLONE_BASE_DIR.mkdir(parents=True, exist_ok=True)

def resolve_repo_path(path_str: str) -> Path:
    path_str = path_str.strip()
    is_url = path_str.startswith(("http://", "https://", "git@", "ssh://"))
    if not is_url:
        p = Path(path_str)
        if not p.exists() or not p.is_dir():
            raise ValueError(f"Path does not exist or is not a directory: {path_str}")
        return p
        
    # Create unique folder name based on URL path
    parsed = urllib.parse.urlparse(path_str)
    clean_path = parsed.path.strip("/").replace(".git", "").replace("/", "_")
    target_dir = CLONE_BASE_DIR / clean_path
    
    # Return cache if already cloned
    if target_dir.exists() and any(target_dir.iterdir()):
        return target_dir
        
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        # Depth 1 clone for speed
        subprocess.run(
            ["git", "clone", "--depth", "1", path_str, str(target_dir)],
            check=True,
            capture_output=True,
            text=True
        )
        return target_dir
    except Exception as e:
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        raise ValueError(f"Failed to clone repository from {path_str}: {str(e)}")

class ScanRequest(BaseModel):
    path: str = Field(..., description="Absolute path or GitHub URL to scan")

class AnalyzeRequest(BaseModel):
    path: str = Field(..., description="Absolute path or GitHub URL to analyze")

@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    """Serves the single-page dashboard UI."""
    html_file = Path(__file__).parent / "index.html"
    if html_file.exists():
        return html_file.read_text(encoding="utf-8")
    return HTMLResponse("<h1>Core Repository Analysis Engine UI</h1><p>index.html not found.</p>")

@app.get("/health")
def health_check():
    """Simple API health check endpoint."""
    return {"status": "healthy"}

@app.post("/scan", response_model=RepositoryMetadata)
def scan_repo(request: ScanRequest):
    """
    Scans repository-level metadata, statistics, CI/CD configs, Docker, package managers, and directories.
    """
    try:
        repo_path = resolve_repo_path(request.path)
        metadata = scan_repository(repo_path)
        return metadata
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected scanner error: {str(e)}")

@app.post("/analyze", response_model=StaticAnalysis)
def analyze_repo(request: AnalyzeRequest):
    """
    Performs full static analysis on the repository files (classes, functions, API routes, DB models, configs).
    """
    global last_analyzed_path
    try:
        repo_path = resolve_repo_path(request.path)
        
        # 1. Scan Metadata
        metadata = scan_repository(repo_path)
        
        # 2. Run Static Analysis Engine
        engine = StaticAnalysisEngine(repo_path)
        analysis = engine.analyze()
        
        # 3. Build Graphs
        kg = build_knowledge_graph(metadata, analysis)
        dg = build_dependency_graph(metadata, analysis)
        
        # 4. Cache results
        normalized_path = str(repo_path.resolve().as_posix())
        analysis_cache[normalized_path] = (metadata, analysis, kg, dg)
        analysis_cache[request.path] = (metadata, analysis, kg, dg)
        
        last_analyzed_path = normalized_path
        
        return analysis
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Static analysis failed: {str(e)}")

class WikiRequest(BaseModel):
    path: str = Field(..., description="Absolute path or GitHub URL to generate wiki for")

@app.post("/wiki/generate")
def generate_wiki_endpoint(request: WikiRequest):
    """
    Analyzes the repository and writes a structured living wiki (markdown files)
    to the repo's 'docs/wiki/' directory.
    """
    try:
        repo_path = resolve_repo_path(request.path)
        metadata = scan_repository(repo_path)
        engine = StaticAnalysisEngine(repo_path)
        analysis = engine.analyze()
        kg = build_knowledge_graph(metadata, analysis)
        dg = build_dependency_graph(metadata, analysis)
        
        from backend.wiki.generator import generate_wiki
        written_files = generate_wiki(repo_path, metadata, analysis, kg, dg)
        
        return {
            "status": "success",
            "repository": metadata.repo_name,
            "output_directory": str((repo_path / "docs" / "wiki").resolve().as_posix()),
            "generated_files": written_files
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Wiki generation failed: {str(e)}")

def get_or_run_analysis(path: Optional[str]):
    """
    Helper to retrieve cached analysis data or execute analysis on the fly if path is provided.
    """
    global last_analyzed_path
    target_path = None
    if path:
        if path in analysis_cache:
            return analysis_cache[path]
        try:
            repo_path = resolve_repo_path(path)
            target_path = str(repo_path.resolve().as_posix())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        if last_analyzed_path:
            target_path = last_analyzed_path
        else:
            raise HTTPException(
                status_code=400, 
                detail="No repository has been analyzed yet. Please specify the 'path' query parameter or call /analyze first."
            )

    # Check if cached
    if target_path in analysis_cache:
        return analysis_cache[target_path]

    # If not cached, analyze it on the fly
    repo_path = Path(target_path)
    try:
        metadata = scan_repository(repo_path)
        engine = StaticAnalysisEngine(repo_path)
        analysis = engine.analyze()
        kg = build_knowledge_graph(metadata, analysis)
        dg = build_dependency_graph(metadata, analysis)
        
        analysis_cache[target_path] = (metadata, analysis, kg, dg)
        if path:
            analysis_cache[path] = (metadata, analysis, kg, dg)
            
        last_analyzed_path = target_path
        
        return metadata, analysis, kg, dg
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lazy analysis of {target_path} failed: {str(e)}")

@app.get("/knowledge-graph", response_model=KnowledgeGraph)
def get_knowledge_graph(path: Optional[str] = Query(None, description="Absolute path to the repository directory")):
    """
    Generates and returns the Knowledge Graph of the analyzed repository.
    """
    _, _, kg, _ = get_or_run_analysis(path)
    return kg

@app.get("/dependency-graph", response_model=DependencyGraph)
def get_dependency_graph(path: Optional[str] = Query(None, description="Absolute path to the repository directory")):
    """
    Generates and returns the Dependency Graph of the analyzed repository.
    """
    _, _, _, dg = get_or_run_analysis(path)
    return dg

@app.get("/prompt/{type}", response_model=PromptPackage)
def get_prompt_package(type: str, path: Optional[str] = Query(None, description="Absolute path to the repository directory")):
    """
    Builds a prompt context package of the specified type (readme, architecture, folder, api).
    """
    type_lower = type.lower()
    if type_lower not in {"readme", "architecture", "folder", "api", "markdown"}:
        raise HTTPException(status_code=400, detail=f"Invalid prompt type: {type}. Must be 'readme', 'architecture', 'folder', 'api', or 'markdown'.")
        
    metadata, analysis, kg, dg = get_or_run_analysis(path)
    
    try:
        builder = PromptBuilder(metadata, analysis, kg, dg)
        package = builder.build_package(type_lower)
        return package
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate prompt package: {str(e)}")

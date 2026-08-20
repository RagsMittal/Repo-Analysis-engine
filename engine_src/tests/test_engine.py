import pytest
import json
from pathlib import Path
from fastapi.testclient import TestClient

from backend.models.schemas import RepositoryMetadata, StaticAnalysis, KnowledgeGraph, DependencyGraph, PromptPackage
from backend.scanner.scanner import scan_repository, get_git_info
from backend.analyzer.python import PythonASTAnalyzer
from backend.analyzer.javascript import JavaScriptAnalyzer
from backend.analyzer.java import JavaAnalyzer
from backend.analyzer.rust import RustAnalyzer
from backend.analyzer.config import ConfigurationParser
from backend.analyzer.parser import StaticAnalysisEngine
from backend.graph.knowledge import build_knowledge_graph
from backend.graph.dependency import build_dependency_graph
from backend.prompts.builder import PromptBuilder
from backend.api.main import app

client = TestClient(app)

# ==========================================
# UNIT TESTS: MODULE 1 — REPOSITORY SCANNER
# ==========================================

def test_scan_empty_repo(setup_test_fixtures):
    """Test scanner on an empty repository."""
    empty_path = setup_test_fixtures / "empty_repo"
    meta = scan_repository(empty_path)
    assert meta.repo_name == "empty_repo"
    assert meta.git_branch == "main"
    assert meta.git_commit == "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0"
    assert meta.stats["total_files"] == 0
    assert meta.stats["total_directories"] == 1 # only '.' is walked, '.git' is ignored
    assert meta.languages == {}

def test_scan_fastapi_repo(setup_test_fixtures):
    """Test scanner on mock FastAPI project."""
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    assert meta.repo_name == "fastapi_repo"
    assert meta.git_branch == "dev"
    assert meta.git_commit == "9999999999999999999999999999999999999999"
    assert "FastAPI" in meta.frameworks
    assert "SQLAlchemy" in meta.frameworks
    assert meta.package_manager == "pip"
    assert meta.build_system == "make"
    assert meta.dockerized is True
    assert "Dockerfile" in [Path(f).name for f in meta.config_files]
    assert ".env.example" in [Path(f).name for f in meta.config_files]
    assert "Python" in meta.languages

def test_scan_nextjs_repo(setup_test_fixtures):
    """Test scanner on mock Next.js project."""
    path = setup_test_fixtures / "nextjs_repo"
    meta = scan_repository(path)
    assert "Next.js" in meta.frameworks
    assert "React" in meta.frameworks
    assert "Prisma" in meta.frameworks
    assert meta.package_manager == "npm"
    assert meta.build_system == "npm"
    assert meta.dockerized is False # docker-compose.yml is present but not Dockerfile
    assert "package.json" in [Path(f).name for f in meta.config_files]
    assert "schema.prisma" in [Path(f).name for f in meta.config_files]
    assert "TypeScript" in meta.languages

def test_scan_react_repo(setup_test_fixtures):
    """Test scanner on mock React project."""
    path = setup_test_fixtures / "react_repo"
    meta = scan_repository(path)
    assert "React" in meta.frameworks
    assert meta.package_manager == "npm"
    assert "TypeScript" in meta.languages

def test_scan_rust_cli(setup_test_fixtures):
    """Test scanner on mock Rust CLI."""
    path = setup_test_fixtures / "rust_cli"
    meta = scan_repository(path)
    assert meta.package_manager == "cargo"
    assert meta.build_system == "cargo"
    assert "Rust" in meta.languages

def test_scan_large_repo(setup_test_fixtures):
    """Test scanner stats on large mock directory."""
    path = setup_test_fixtures / "large_repo"
    meta = scan_repository(path)
    assert meta.stats["total_files"] == 50
    assert "Python" in meta.languages

def test_scan_invalid_path():
    """Test scanner raises error on non-existent directory."""
    with pytest.raises(ValueError):
        scan_repository(Path("C:/nonexistent_folder_abc_123"))

def test_get_git_info_no_git(tmp_path):
    """Test git info returns (None, None) when no git present."""
    branch, commit = get_git_info(tmp_path)
    assert branch is None
    assert commit is None


# ==========================================
# UNIT TESTS: MODULE 2 — STATIC ANALYSIS
# ==========================================

def test_python_analyzer_classes(setup_test_fixtures):
    """Test python AST class extraction."""
    path = setup_test_fixtures / "fastapi_repo"
    analyzer = PythonASTAnalyzer(path)
    result = analyzer.analyze_file(path / "app" / "models.py")
    
    classes = result["classes"]
    assert len(classes) == 3 # Base, User, Post
    
    user_class = next(c for c in classes if c.name == "User")
    assert user_class.parent_classes == ["Base"]
    assert user_class.methods == []

def test_python_analyzer_functions(setup_test_fixtures):
    """Test python AST function extraction."""
    path = setup_test_fixtures / "fastapi_repo"
    analyzer = PythonASTAnalyzer(path)
    result = analyzer.analyze_file(path / "app" / "main.py")
    
    functions = result["functions"]
    assert len(functions) == 2 # list_users, create_user
    
    list_users = next(f for f in functions if f.name == "list_users")
    assert "limit" in list_users.signature
    assert list_users.docstring == "List all registered users."
    assert list_users.visibility == "public"

def test_python_analyzer_api_routes(setup_test_fixtures):
    """Test python AST API routes detection."""
    path = setup_test_fixtures / "fastapi_repo"
    analyzer = PythonASTAnalyzer(path)
    result = analyzer.analyze_file(path / "app" / "main.py")
    
    routes = result["api_routes"]
    assert len(routes) == 2
    
    get_route = next(r for r in routes if r.http_method == "GET")
    assert get_route.route == "/users"
    assert get_route.handler == "list_users"
    assert any(p.name == "limit" for p in get_route.parameters)

def test_python_analyzer_db_models(setup_test_fixtures):
    """Test python AST SQLAlchemy DB model detection."""
    path = setup_test_fixtures / "fastapi_repo"
    analyzer = PythonASTAnalyzer(path)
    result = analyzer.analyze_file(path / "app" / "models.py")
    
    db_models = result["db_models"]
    assert len(db_models) == 2 # User, Post (Base doesn't have columns/fields usually)
    
    user_model = next(m for m in db_models if m.model_name == "User")
    assert any(f.name == "name" and f.type == "String(50)" for f in user_model.fields)
    assert any(r.target_model == "Post" for r in user_model.relationships)

def test_javascript_analyzer_imports_exports(setup_test_fixtures):
    """Test JS/TS imports and exports."""
    path = setup_test_fixtures / "nextjs_repo"
    analyzer = JavaScriptAnalyzer(path)
    result = analyzer.analyze_file(path / "app" / "api" / "users" / "route.ts")
    
    module = result["module"]
    assert "NextResponse" in module.imports
    assert "GET" in module.exports
    assert "POST" in module.exports

def test_javascript_analyzer_classes_typeorm(setup_test_fixtures):
    """Test TS class parsing mock."""
    # Write a quick TypeORM file
    path = setup_test_fixtures / "nextjs_repo"
    entity_file = path / "Entity.ts"
    entity_file.write_text(
        "import { Entity, PrimaryGeneratedColumn, Column, ManyToOne } from 'typeorm'\n"
        "import { Group } from './Group'\n"
        "@Entity()\n"
        "export class UserEntity {\n"
        "  @PrimaryGeneratedColumn()\n"
        "  id: number;\n"
        "  @Column()\n"
        "  name: string;\n"
        "  @ManyToOne(() => Group, group => group.users)\n"
        "  group: Group;\n"
        "}\n",
        encoding="utf-8"
    )
    
    analyzer = JavaScriptAnalyzer(path)
    result = analyzer.analyze_file(entity_file)
    assert result["orm"] == "TypeORM"
    assert len(result["classes"]) == 1
    assert len(result["db_models"]) == 1
    
    db = result["db_models"][0]
    assert db.model_name == "UserEntity"
    assert any(f.name == "name" and f.type == "string" for f in db.fields)
    assert any(r.type == "ManyToOne" and r.target_model == "Group" for r in db.relationships)

def test_javascript_analyzer_api_routes(setup_test_fixtures):
    """Test Express and Next.js route parsing."""
    path = setup_test_fixtures / "nextjs_repo"
    analyzer = JavaScriptAnalyzer(path)
    
    # 1. Next.js App router api route
    result = analyzer.analyze_file(path / "app" / "api" / "users" / "route.ts")
    assert len(result["api_routes"]) == 2 # GET and POST
    assert all(r.route == "/api/users" for r in result["api_routes"])
    
    # 2. Next.js Pages router api route
    result_page = analyzer.analyze_file(path / "pages" / "api" / "hello.ts")
    assert len(result_page["api_routes"]) >= 1
    assert result_page["api_routes"][0].route == "/api/hello"

def test_javascript_analyzer_prisma(setup_test_fixtures):
    """Test Prisma schema parser."""
    path = setup_test_fixtures / "nextjs_repo"
    analyzer = JavaScriptAnalyzer(path)
    result = analyzer.analyze_file(path / "prisma" / "schema.prisma")
    
    assert result["orm"] == "Prisma"
    assert len(result["db_models"]) == 2 # User, Post
    
    user_db = next(m for m in result["db_models"] if m.model_name == "User")
    assert any(f.name == "email" and f.type == "String" for f in user_db.fields)
    assert any(r.target_model == "Post" for r in user_db.relationships)

def test_java_analyzer_spring_boot(setup_test_fixtures):
    """Test Spring Boot basic endpoint detection."""
    # Write a Java RestController
    path = setup_test_fixtures / "empty_repo" # use empty
    java_file = path / "UserController.java"
    java_file.write_text(
        "package com.example.demo;\n"
        "import org.springframework.web.bind.annotation.*;\n"
        "@RestController\n"
        "@RequestMapping(\"/api/v1\")\n"
        "public class UserController {\n"
        "    @GetMapping(\"/users\")\n"
        "    public List<User> getAllUsers() {\n"
        "        return userService.findAll();\n"
        "    }\n"
        "    @PostMapping(\"/users\")\n"
        "    public User createUser(@RequestBody User user) {\n"
        "        return userService.save(user);\n"
        "    }\n"
        "}\n",
        encoding="utf-8"
    )
    
    analyzer = JavaAnalyzer(path)
    result = analyzer.analyze_file(java_file)
    
    assert len(result["classes"]) == 1
    assert result["classes"][0].name == "UserController"
    assert "getAllUsers" in result["classes"][0].methods
    
    routes = result["api_routes"]
    assert len(routes) == 2
    get_route = next(r for r in routes if r.http_method == "GET")
    assert get_route.route == "/api/v1/users"
    assert get_route.handler == "UserController.getAllUsers"

def test_rust_analyzer(setup_test_fixtures):
    """Test Rust struct and function parsing."""
    path = setup_test_fixtures / "rust_cli"
    analyzer = RustAnalyzer(path)
    result = analyzer.analyze_file(path / "src" / "main.rs")
    
    assert len(result["classes"]) == 1
    assert result["classes"][0].name == "Point"
    assert "new" in result["classes"][0].methods
    
    funcs = result["functions"]
    assert any(f.name == "new" and f.visibility == "public" for f in funcs)
    assert any(f.name == "main" and f.visibility == "private" for f in funcs)
    
    # Check docstring
    pt_struct_func = next(f for f in funcs if f.name == "new")
    assert pt_struct_func.docstring is None # it was on struct, not method
    
    # Let's inspect imports
    assert "std::collections::HashMap" in result["module"].imports

def test_configuration_parser(setup_test_fixtures):
    """Test config files parser."""
    path = setup_test_fixtures / "fastapi_repo"
    parser = ConfigurationParser(path)
    config = parser.analyze()
    
    assert "PORT" in config["environment_variables"]
    assert "DATABASE_URL" in config["environment_variables"]
    assert "JWT_SECRET" in config["environment_variables"]
    assert config["docker"]["base_image"] == "python:3.11-slim"
    assert 8000 in config["docker"]["exposed_ports"]
    assert "build" in config["makefiles"]
    assert "run" in config["makefiles"]
    assert "test" in config["makefiles"]


# ==========================================
# UNIT TESTS: MODULE 3 — KNOWLEDGE GRAPH
# ==========================================

def test_knowledge_graph_building(setup_test_fixtures):
    """Test knowledge graph nodes and edges construction."""
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    
    kg = build_knowledge_graph(meta, analysis)
    
    # Assert nodes
    node_types = {n.type for n in kg.nodes}
    assert "Repository" in node_types
    assert "File" in node_types
    assert "Class" in node_types
    assert "Function" in node_types
    assert "ApiRoute" in node_types
    assert "DatabaseModel" in node_types
    assert "Configuration" in node_types
    
    # Assert edges
    edge_types = {e.type for e in kg.edges}
    assert "contains" in edge_types
    assert "exposes" in edge_types
    assert "references" in edge_types


# ==========================================
# UNIT TESTS: MODULE 4 — DEPENDENCY GRAPH
# ==========================================

def test_dependency_graph_building(setup_test_fixtures):
    """Test dependency graph adjacency list, mermaid, and dot outputs."""
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    
    dg = build_dependency_graph(meta, analysis)
    
    assert "main" in dg.adjacency_list
    assert "models" in dg.adjacency_list["main"]
    assert "database" in dg.adjacency_list["main"]
    assert "SQLAlchemy" in dg.adjacency_list["models"]
    
    assert "graph TD" in dg.mermaid
    assert "digraph G" in dg.graphviz


# ==========================================
# UNIT TESTS: MODULE 5 — PROMPT BUILDER
# ==========================================

def test_prompt_builder_readme(setup_test_fixtures):
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)
    
    builder = PromptBuilder(meta, analysis, kg, dg)
    pkg = builder.build_package("readme")
    
    assert pkg.type == "readme"
    assert pkg.content["repo_name"] == "fastapi_repo"
    assert "Dockerized deployment" in pkg.content["features"]

def test_prompt_builder_architecture(setup_test_fixtures):
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)
    
    builder = PromptBuilder(meta, analysis, kg, dg)
    pkg = builder.build_package("architecture")
    
    assert pkg.type == "architecture"
    assert "knowledge_graph" in pkg.content
    assert "dependency_graph" in pkg.content
    assert len(pkg.content["main_modules"]) > 0

def test_prompt_builder_folder(setup_test_fixtures):
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)
    
    builder = PromptBuilder(meta, analysis, kg, dg)
    pkg = builder.build_package("folder")
    
    assert pkg.type == "folder"
    assert "app" in pkg.content["folders"]
    assert len(pkg.content["folders"]["app"]["classes"]) > 0

def test_prompt_builder_api(setup_test_fixtures):
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)
    
    builder = PromptBuilder(meta, analysis, kg, dg)
    pkg = builder.build_package("api")
    
    assert pkg.type == "api"
    assert len(pkg.content["routes"]) == 2
    assert len(pkg.content["models"]) == 2
    assert pkg.content["authentication"]["detected"] is True
    assert any("JWT_SECRET" in ind for ind in pkg.content["authentication"]["indicators"])

def test_prompt_builder_markdown(setup_test_fixtures):
    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)
    
    builder = PromptBuilder(meta, analysis, kg, dg)
    pkg = builder.build_package("markdown")
    
    assert pkg.type == "markdown"
    md = pkg.content["markdown"]
    assert "# Repository Analysis Context" in md
    assert "## 1. Repository Metadata" in md
    assert "## 2. Directory Structure" in md
    assert "## 3. Architecture & Dependencies" in md
    assert "## 4. API Endpoints" in md


# ==========================================
# INTEGRATION & API ENDPOINT TESTS
# ==========================================

def test_api_health():
    """Test health check route."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}

def test_api_scan(setup_test_fixtures):
    """Test scan POST endpoint."""
    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    response = client.post("/scan", json={"path": path})
    assert response.status_code == 200
    
    data = response.json()
    assert data["repo_name"] == "fastapi_repo"
    assert "FastAPI" in data["frameworks"]
    # Verify matches RepositoryMetadata structure
    RepositoryMetadata(**data)

def test_api_analyze(setup_test_fixtures):
    """Test analyze POST endpoint and cache setup."""
    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    response = client.post("/analyze", json={"path": path})
    assert response.status_code == 200
    
    data = response.json()
    assert len(data["classes"]) > 0
    assert len(data["functions"]) > 0
    # Verify matches StaticAnalysis structure
    StaticAnalysis(**data)

def test_api_lazy_endpoints_without_path(setup_test_fixtures):
    """Test lazy queries that retrieve last analyzed cached data."""
    # First analyze
    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    client.post("/analyze", json={"path": path})
    
    # Query knowledge graph
    response_kg = client.get("/knowledge-graph")
    assert response_kg.status_code == 200
    kg_data = response_kg.json()
    KnowledgeGraph(**kg_data)
    
    # Query dependency graph
    response_dg = client.get("/dependency-graph")
    assert response_dg.status_code == 200
    dg_data = response_dg.json()
    DependencyGraph(**dg_data)
    
    # Query prompt
    response_prompt = client.get("/prompt/readme")
    assert response_prompt.status_code == 200
    pkg_data = response_prompt.json()
    PromptPackage(**pkg_data)

def test_api_endpoints_with_explicit_path(setup_test_fixtures):
    """Test endpoints when passing path query parameter directly."""
    path = str((setup_test_fixtures / "nextjs_repo").resolve().as_posix())
    
    # GET knowledge-graph
    response_kg = client.get(f"/knowledge-graph?path={path}")
    assert response_kg.status_code == 200
    assert len(response_kg.json()["nodes"]) > 0
    
    # GET dependency-graph
    response_dg = client.get(f"/dependency-graph?path={path}")
    assert response_dg.status_code == 200
    assert "route" in response_dg.json()["adjacency_list"]

def test_api_invalid_path():
    """Test API handles invalid paths gracefully."""
    response = client.post("/scan", json={"path": "C:/nonexistent_folder_xyz_999"})
    assert response.status_code == 400
    
    response = client.post("/analyze", json={"path": "C:/nonexistent_folder_xyz_999"})
    assert response.status_code == 400

def test_api_invalid_prompt_type(setup_test_fixtures):
    """Test prompt endpoints with invalid prompt type."""
    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    client.post("/analyze", json={"path": path})
    
    response = client.get("/prompt/invalid_type")
    assert response.status_code == 400

def test_output_deterministic_snapshots(setup_test_fixtures):
    """Snapshot verification to ensure outputs are perfectly deterministic."""
    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    
    # First call
    res1 = client.post("/analyze", json={"path": path}).json()
    kg1 = client.get(f"/knowledge-graph?path={path}").json()
    dg1 = client.get(f"/dependency-graph?path={path}").json()
    p1 = client.get(f"/prompt/api?path={path}").json()
    
    # Second call
    res2 = client.post("/analyze", json={"path": path}).json()
    kg2 = client.get(f"/knowledge-graph?path={path}").json()
    dg2 = client.get(f"/dependency-graph?path={path}").json()
    p2 = client.get(f"/prompt/api?path={path}").json()
    
    # Assert exact match
    assert json.dumps(res1, sort_keys=True) == json.dumps(res2, sort_keys=True)
    assert json.dumps(kg1, sort_keys=True) == json.dumps(kg2, sort_keys=True)
    assert json.dumps(dg1, sort_keys=True) == json.dumps(dg2, sort_keys=True)
    assert json.dumps(p1, sort_keys=True) == json.dumps(p2, sort_keys=True)


# ==========================================
# ADDITIONAL UNIT & COVERAGE BOOSTING TESTS
# ==========================================

def test_python_analyzer_flask_routes(tmp_path):
    """Test Flask route parsing."""
    analyzer = PythonASTAnalyzer(tmp_path)
    file_path = tmp_path / "flask_app.py"
    file_path.write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/items', methods=['POST', 'GET'])\n"
        "def manage_items():\n"
        "    return 'items'\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    assert len(result["api_routes"]) == 1
    route = result["api_routes"][0]
    assert route.route == "/items"
    assert "POST" in route.http_method
    assert "GET" in route.http_method
    assert route.handler == "manage_items"

def test_python_analyzer_django_routes(tmp_path):
    """Test Django urls.py route parsing."""
    analyzer = PythonASTAnalyzer(tmp_path)
    file_path = tmp_path / "urls.py"
    file_path.write_text(
        "from django.urls import path\n"
        "from . import views\n"
        "urlpatterns = [\n"
        "    path('home/', views.home, name='home'),\n"
        "    path('api/v1/data', views.DataView.as_view()),\n"
        "]\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    assert len(result["api_routes"]) == 2
    assert any(r.route == "home/" for r in result["api_routes"])
    assert any(r.route == "api/v1/data" for r in result["api_routes"])

def test_python_analyzer_django_orm(tmp_path):
    """Test Django ORM models parsing."""
    analyzer = PythonASTAnalyzer(tmp_path)
    file_path = tmp_path / "models.py"
    file_path.write_text(
        "from django.db import models\n"
        "class Category(models.Model):\n"
        "    title = models.CharField(max_length=100)\n"
        "class Product(models.Model):\n"
        "    name = models.CharField(max_length=100)\n"
        "    category = models.ForeignKey(Category, on_delete=models.CASCADE)\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    assert len(result["db_models"]) == 2
    cat_model = next(m for m in result["db_models"] if m.model_name == "Category")
    prod_model = next(m for m in result["db_models"] if m.model_name == "Product")
    assert any(f.name == "title" and f.type == "CharField" for f in cat_model.fields)
    assert any(r.type == "ForeignKey" and r.target_model == "Unknown" for r in prod_model.relationships)

def test_python_analyzer_signatures(tmp_path):
    """Test python signature building for varargs, kwonlyargs, posonlyargs."""
    analyzer = PythonASTAnalyzer(tmp_path)
    file_path = tmp_path / "sigs.py"
    file_path.write_text(
        "def func(a, b=1, *args, c, d=2, **kwargs):\n"
        "    pass\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    func = result["functions"][0]
    assert "func(a" in func.signature
    assert "*args" in func.signature
    assert "c" in func.signature
    assert "**kwargs" in func.signature

def test_javascript_analyzer_jsdoc(tmp_path):
    """Test JSDoc multiline extraction in JavaScript."""
    analyzer = JavaScriptAnalyzer(tmp_path)
    file_path = tmp_path / "helper.js"
    file_path.write_text(
        "/**\n"
        " * Add two numbers.\n"
        " * @param {number} a\n"
        " * @param {number} b\n"
        " */\n"
        "function add(a, b) {\n"
        "  return a + b;\n"
        "}\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    assert len(result["functions"]) == 1
    func = result["functions"][0]
    assert "Add two numbers." in func.docstring
    assert "@param {number} a" in func.docstring

def test_javascript_analyzer_commonjs(tmp_path):
    """Test CommonJS require destructured imports extraction."""
    analyzer = JavaScriptAnalyzer(tmp_path)
    file_path = tmp_path / "index.js"
    file_path.write_text(
        "const { client, query } = require('db-module');\n"
        "require('dotenv').config();\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    imports = result["module"].imports
    assert "db-module" in imports
    assert "client" in imports
    assert "query" in imports
    assert "dotenv" in imports

def test_javascript_analyzer_express_params(tmp_path):
    """Test Express route parameters parsing."""
    analyzer = JavaScriptAnalyzer(tmp_path)
    file_path = tmp_path / "server.js"
    file_path.write_text(
        "app.get('/api/users/:id/posts/:postId', (req, res) => {});\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    assert len(result["api_routes"]) == 1
    route = result["api_routes"][0]
    assert any(p.name == "id" for p in route.parameters)
    assert any(p.name == "postId" for p in route.parameters)

def test_config_parser_codebase_env_vars(tmp_path):
    """Test env vars extraction from codebase files."""
    # Create code files with env usages
    (tmp_path / "app.py").write_text("py_var = os.environ.get('PYTHON_ENV_KEY')\nos.environ['PY_ENV_KEY2'] = '1'\n", encoding="utf-8")
    (tmp_path / "index.js").write_text("const jsVar = process.env.NODE_ENV_KEY;\n", encoding="utf-8")
    (tmp_path / "App.java").write_text("String jVar = System.getenv(\"JAVA_ENV_KEY\");\n", encoding="utf-8")
    (tmp_path / "main.rs").write_text("let r_var = env::var(\"RUST_ENV_KEY\");\n", encoding="utf-8")
    
    parser = ConfigurationParser(tmp_path)
    config = parser.analyze()
    assert "PYTHON_ENV_KEY" in config["environment_variables"]
    assert "PY_ENV_KEY2" in config["environment_variables"]
    assert "NODE_ENV_KEY" in config["environment_variables"]
    assert "JAVA_ENV_KEY" in config["environment_variables"]
    assert "RUST_ENV_KEY" in config["environment_variables"]

def test_config_parser_docker_compose_variants(tmp_path):
    """Test different compose file names and formats parsing."""
    compose_file = tmp_path / "compose.yaml"
    compose_file.write_text(
        "services:\n"
        "  api-service:\n"
        "    image: node:18\n"
        "  redis-cache:\n"
        "    image: redis:alpine\n",
        encoding="utf-8"
    )
    parser = ConfigurationParser(tmp_path)
    config = parser.analyze()
    assert "api-service" in config["compose"]
    assert "redis-cache" in config["compose"]

def test_config_parser_github_actions(tmp_path):
    """Test github actions workflows parsing."""
    workflows_dir = tmp_path / ".github" / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    (workflows_dir / "ci.yml").write_text(
        "name: Continuous Integration\n"
        "on:\n"
        "  push:\n"
        "    branches: [ main ]\n"
        "  pull_request:\n",
        encoding="utf-8"
    )
    parser = ConfigurationParser(tmp_path)
    config = parser.analyze()
    assert len(config["github_actions"]) == 1
    wf = config["github_actions"][0]
    assert wf["name"] == "Continuous Integration"
    assert "push" in wf["triggers"]
    assert "pull_request" in wf["triggers"]

def test_config_parser_makefiles(tmp_path):
    """Test targets extraction from complex Makefile."""
    makefile = tmp_path / "Makefile"
    makefile.write_text(
        ".PHONY: all clean\n"
        "all: build test\n"
        "build: clean\n"
        "\tgo build .\n"
        "clean:\n"
        "\trm -rf dist\n",
        encoding="utf-8"
    )
    parser = ConfigurationParser(tmp_path)
    config = parser.analyze()
    assert "all" in config["makefiles"]
    assert "build" in config["makefiles"]
    assert "clean" in config["makefiles"]

def test_scanner_git_detached_head(tmp_path):
    """Test Git info extraction when HEAD is detached (directly contains commit hash)."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "HEAD").write_text("abcdefabcdefabcdefabcdefabcdefabcdef1234\n", encoding="utf-8")
    
    meta = scan_repository(tmp_path)
    assert meta.git_branch == "HEAD"
    assert meta.git_commit == "abcdefabcdefabcdefabcdefabcdefabcdef1234"

def test_scanner_git_cli_fallback(tmp_path):
    """Test Git info CLI fallback when .git dir has no files."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    # No HEAD file will trigger failure inside direct reader, prompting CLI fallback
    
    meta = scan_repository(tmp_path)
    # Since it's a mock temp folder, git rev-parse command will fail, returning (None, None)
    assert meta.git_branch is None
    assert meta.git_commit is None

def test_scanner_build_systems_package_managers(tmp_path):
    """Test package manager and build system detection configurations."""
    # 1. Pipenv
    pip_dir = tmp_path / "pipenv"
    pip_dir.mkdir()
    (pip_dir / "Pipfile").touch()
    meta = scan_repository(pip_dir)
    assert meta.package_manager == "pipenv"
    
    # 2. Yarn
    yarn_dir = tmp_path / "yarn"
    yarn_dir.mkdir()
    (yarn_dir / "package.json").write_text("{}", encoding="utf-8")
    (yarn_dir / "yarn.lock").touch()
    meta = scan_repository(yarn_dir)
    assert meta.package_manager == "yarn"
    
    # 3. Pnpm
    pnpm_dir = tmp_path / "pnpm"
    pnpm_dir.mkdir()
    (pnpm_dir / "package.json").write_text("{}", encoding="utf-8")
    (pnpm_dir / "pnpm-lock.yaml").touch()
    meta = scan_repository(pnpm_dir)
    assert meta.package_manager == "pnpm"

def test_python_analyzer_error_handling():
    """Test python analyzer handles non-existent or invalid files gracefully."""
    analyzer = PythonASTAnalyzer(Path("C:/"))
    result = analyzer.analyze_file(Path("C:/nonexistent_file_xyz_123.py"))
    assert result["classes"] == []
    assert result["functions"] == []

def test_javascript_analyzer_error_handling():
    """Test JS analyzer handles invalid files gracefully."""
    analyzer = JavaScriptAnalyzer(Path("C:/"))
    result = analyzer.analyze_file(Path("C:/nonexistent_file_xyz_123.js"))
    assert result["classes"] == []
    assert result["functions"] == []

def test_config_parser_error_handling():
    """Test config parser doesn't crash when files are corrupted."""
    parser = ConfigurationParser(Path("C:/nonexistent_dir_abc_123"))
    result = parser.analyze()
    assert result["environment_variables"] == []
    assert result["github_actions"] == []

def test_config_parser_nextjs(setup_test_fixtures):
    """Test config parser on nextjs fixture (ESlint, Prettier, compose services)."""
    path = setup_test_fixtures / "nextjs_repo"
    parser = ConfigurationParser(path)
    config = parser.analyze()
    assert "web" in config["compose"]
    assert "db" in config["compose"]
    assert "ESLint" in config["linting"] or "ESLint (package.json)" in config["linting"]
    assert "Prettier" in config["formatting"] or "Prettier (package.json)" in config["formatting"]

def test_scanner_maven_gradle(tmp_path):
    """Test scanner on Maven and Gradle configurations."""
    # 1. Maven Spring Boot
    maven_dir = tmp_path / "maven"
    maven_dir.mkdir()
    (maven_dir / "pom.xml").write_text("<dependency>spring-boot-starter-web</dependency>", encoding="utf-8")
    meta_m = scan_repository(maven_dir)
    assert meta_m.package_manager == "maven"
    assert meta_m.build_system == "maven"
    assert "Spring Boot" in meta_m.frameworks

    # 2. Gradle Spring Boot
    gradle_dir = tmp_path / "gradle"
    gradle_dir.mkdir()
    (gradle_dir / "build.gradle").write_text("implementation 'org.springframework.boot:spring-boot-starter-web'", encoding="utf-8")
    meta_g = scan_repository(gradle_dir)
    assert meta_g.package_manager == "gradle"
    assert meta_g.build_system == "gradle"
    assert "Spring Boot" in meta_g.frameworks

def test_scanner_git_packed_refs(tmp_path):
    """Test scanner reads branch info from packed-refs when individual branch files are missing."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "HEAD").write_text("ref: refs/heads/release\n", encoding="utf-8")
    (git_dir / "packed-refs").write_text(
        "# pack-refs with: peeled fully-peeled\n"
        "2222222222222222222222222222222222222222 refs/heads/release\n"
        "1111111111111111111111111111111111111111 refs/heads/main\n",
        encoding="utf-8"
    )
    meta = scan_repository(tmp_path)
    assert meta.git_branch == "release"
    assert meta.git_commit == "2222222222222222222222222222222222222222"

def test_python_analyzer_mapped_annotations(tmp_path):
    """Test Python AST analyzer resolves SQLAlchemy Mapped relation annotations."""
    analyzer = PythonASTAnalyzer(tmp_path)
    file_path = tmp_path / "models2.py"
    file_path.write_text(
        "from sqlalchemy.orm import Mapped, relationship\n"
        "class Parent(Base):\n"
        "    children: Mapped[List['Child']] = relationship()\n",
        encoding="utf-8"
    )
    result = analyzer.analyze_file(file_path)
    db_models = result["db_models"]
    assert len(db_models) == 1
    assert db_models[0].model_name == "Parent"
    assert db_models[0].relationships[0].target_model == "List['Child']"

def test_config_parser_all_configs(tmp_path):
    """Test config parser detects all miscellaneous formatters, linters, and docker compose files."""
    (tmp_path / "docker-compose.yaml").write_text("services:\n  app:\n    image: 1\n", encoding="utf-8")
    (tmp_path / "eslint.config.js").touch()
    (tmp_path / "prettier.config.js").touch()
    (tmp_path / "rustfmt.toml").touch()
    (tmp_path / ".flake8").touch()
    (tmp_path / "pylintrc").touch()
    (tmp_path / "pyproject.toml").write_text("[tool.poetry]\n[tool.ruff]\n[tool.black]\n", encoding="utf-8")

    parser = ConfigurationParser(tmp_path)
    config = parser.analyze()
    assert "app" in config["compose"]
    assert "ESLint" in config["linting"]
    assert "Prettier" in config["formatting"]
    assert "Rustfmt" in config["formatting"]
    assert "Flake8" in config["linting"]
    assert "Pylint" in config["linting"]
    assert "Ruff (pyproject.toml)" in config["linting"]
    assert "Black (pyproject.toml)" in config["formatting"]

def test_scanner_all_config_files_and_languages(tmp_path):
    """Test scanner on multiple miscellaneous files and languages to cover LOC and framework matching branches."""
    (tmp_path / ".gitlab-ci.yml").touch()
    (tmp_path / "poetry.lock").touch()
    (tmp_path / "Cargo.lock").touch()
    (tmp_path / "Pipfile.lock").touch()
    
    # Touch files for other languages
    (tmp_path / "file.go").write_text("package main\n", encoding="utf-8")
    (tmp_path / "file.cpp").write_text("int main() {}\n", encoding="utf-8")
    (tmp_path / "file.cs").write_text("class C {}\n", encoding="utf-8")
    (tmp_path / "file.sh").write_text("echo 1\n", encoding="utf-8")
    (tmp_path / "file.md").write_text("# Hello\n", encoding="utf-8")

    meta = scan_repository(tmp_path)
    assert "GitLab CI" in meta.ci_cd
    assert meta.package_manager in {"poetry", "cargo", "pipenv"}
    assert "Go" in meta.languages
    assert "C++" in meta.languages
    assert "C#" in meta.languages
    assert "Shell" in meta.languages
    assert "Markdown" in meta.languages

from unittest.mock import patch

@patch("httpx.get")
@patch("httpx.post")
def test_wiki_generator(mock_post, mock_get, setup_test_fixtures):
    """Test wiki generation logic on fastapi_repo fixture with mocked LM Studio completions."""
    mock_get.return_value.status_code = 200
    mock_get.return_value.json.return_value = {"data": [{"id": "gpt-oss-20b"}]}
    mock_post.return_value.status_code = 200
    mock_post.return_value.json.return_value = {
        "choices": [
            {"message": {"content": "Mocked AI wiki page content for fastapi_repo - Codebase Wiki."}}
        ]
    }

    path = setup_test_fixtures / "fastapi_repo"
    meta = scan_repository(path)
    engine = StaticAnalysisEngine(path)
    analysis = engine.analyze()
    kg = build_knowledge_graph(meta, analysis)
    dg = build_dependency_graph(meta, analysis)

    from backend.wiki.generator import generate_wiki
    written_files = generate_wiki(path, meta, analysis, kg, dg)
    
    assert len(written_files) == 5
    assert all((path / f).exists() for f in written_files)
    
    # Check that Home.md has expected content
    home_text = (path / "docs" / "wiki" / "Home.md").read_text(encoding="utf-8")
    assert "Mocked AI wiki page content for fastapi_repo" in home_text

@patch("httpx.get")
@patch("httpx.post")
def test_api_wiki_generate(mock_post, mock_get, setup_test_fixtures):
    """Test wiki generation API endpoint with mocked LM Studio completions."""
    mock_get.return_value.status_code = 200
    mock_get.return_value.json.return_value = {"data": [{"id": "gpt-oss-20b"}]}
    mock_post.return_value.status_code = 200
    mock_post.return_value.json.return_value = {
        "choices": [
            {"message": {"content": "Mocked AI wiki page content for fastapi_repo."}}
        ]
    }

    path = str((setup_test_fixtures / "fastapi_repo").resolve().as_posix())
    
    response = client.post("/wiki/generate", json={"path": path})
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["status"] == "success"
    assert len(res_data["generated_files"]) == 5






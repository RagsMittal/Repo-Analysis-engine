from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

# --- Module 1: Repository Scanner Models ---

class RepositoryMetadata(BaseModel):
    repo_name: str = Field(..., description="Name of the repository")
    git_branch: Optional[str] = Field(None, description="Current git branch name")
    git_commit: Optional[str] = Field(None, description="Current git commit hash")
    languages: Dict[str, float] = Field(default_factory=dict, description="Detected languages and their percentage share")
    frameworks: List[str] = Field(default_factory=list, description="Detected frameworks")
    package_manager: Optional[str] = Field(None, description="Detected package manager")
    build_system: Optional[str] = Field(None, description="Detected build system")
    ci_cd: List[str] = Field(default_factory=list, description="Detected CI/CD workflows/files")
    dockerized: bool = Field(False, description="Is docker config present")
    config_files: List[str] = Field(default_factory=list, description="List of detected configuration files")
    directory_tree: Dict[str, Any] = Field(default_factory=dict, description="Hierarchical directory tree representation")
    stats: Dict[str, Any] = Field(default_factory=dict, description="Summary statistics (LOC, counts)")


# --- Module 2: Static Analysis Models ---

class ClassInfo(BaseModel):
    name: str = Field(..., description="Name of the class")
    file_path: str = Field(..., description="Path to the source file relative to the repo root")
    parent_classes: List[str] = Field(default_factory=list, description="List of parent/base classes")
    methods: List[str] = Field(default_factory=list, description="List of method names")


class FunctionInfo(BaseModel):
    name: str = Field(..., description="Name of the function")
    signature: str = Field(..., description="Function signature including arguments")
    file_path: str = Field(..., description="Path to the source file relative to the repo root")
    docstring: Optional[str] = Field(None, description="Function docstring")
    visibility: str = Field("public", description="Visibility level: public, private, protected")


class ModuleInfo(BaseModel):
    name: str = Field(..., description="Module identifier or file name")
    file_path: str = Field(..., description="Path to the source file relative to the repo root")
    imports: List[str] = Field(default_factory=list, description="List of imported modules or symbols")
    exports: List[str] = Field(default_factory=list, description="List of exported symbols")
    relationships: List[str] = Field(default_factory=list, description="Relationships with other modules")


class ParameterInfo(BaseModel):
    name: str = Field(..., description="Parameter name")
    type_annotation: Optional[str] = Field(None, description="Type annotation of parameter")
    required: bool = Field(True, description="Is the parameter required")


class ApiRouteInfo(BaseModel):
    route: str = Field(..., description="HTTP Route pattern")
    http_method: str = Field(..., description="HTTP verb/method (e.g. GET, POST)")
    handler: str = Field(..., description="Name of handler method or function")
    parameters: List[ParameterInfo] = Field(default_factory=list, description="Endpoint parameters")
    file_path: str = Field(..., description="Path to the file defining this route")


class DbModelField(BaseModel):
    name: str = Field(..., description="Field/Column name")
    type: str = Field(..., description="Field type")


class DbModelRelationship(BaseModel):
    type: str = Field(..., description="Type of relationship (e.g. ManyToOne, OneToMany)")
    target_model: str = Field(..., description="The target model name")


class DbModelInfo(BaseModel):
    model_name: str = Field(..., description="Name of the database model")
    fields: List[DbModelField] = Field(default_factory=list, description="List of fields/columns")
    relationships: List[DbModelRelationship] = Field(default_factory=list, description="Model relationships")


class DatabaseInfo(BaseModel):
    orm: Optional[str] = Field(None, description="Detected ORM (SQLAlchemy, Prisma, Django ORM, TypeORM)")
    models: List[DbModelInfo] = Field(default_factory=list, description="Detected DB models")


class ConfigurationInfo(BaseModel):
    environment_variables: List[str] = Field(default_factory=list, description="Environment variables used or defined")
    docker: Dict[str, Any] = Field(default_factory=dict, description="Docker config info")
    github_actions: List[Dict[str, Any]] = Field(default_factory=list, description="GitHub actions workflows")
    makefiles: List[str] = Field(default_factory=list, description="Targets defined in Makefiles")
    compose: List[str] = Field(default_factory=list, description="Docker Compose services")
    linting: List[str] = Field(default_factory=list, description="Linting tool config files")
    formatting: List[str] = Field(default_factory=list, description="Formatting tool config files")


class StaticAnalysis(BaseModel):
    classes: List[ClassInfo] = Field(default_factory=list, description="List of analyzed classes")
    functions: List[FunctionInfo] = Field(default_factory=list, description="List of analyzed functions")
    modules: List[ModuleInfo] = Field(default_factory=list, description="List of analyzed modules")
    api_routes: List[ApiRouteInfo] = Field(default_factory=list, description="List of API routes")
    database: DatabaseInfo = Field(default_factory=lambda: DatabaseInfo(), description="Database schema info")
    configuration: ConfigurationInfo = Field(default_factory=lambda: ConfigurationInfo(), description="Configuration details")


# --- Module 3: Knowledge Graph Models ---

class GraphNode(BaseModel):
    id: str = Field(..., description="Unique node ID")
    label: str = Field(..., description="Human readable node label")
    type: str = Field(..., description="Type of node: Repository, Directory, File, Module, Class, Function, ApiRoute, DatabaseModel, Configuration, Dependency")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Additional node metadata")


class GraphEdge(BaseModel):
    source: str = Field(..., description="Source node ID")
    target: str = Field(..., description="Target node ID")
    type: str = Field(..., description="Type of edge: imports, inherits, calls, contains, depends_on, exposes, references")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Additional edge metadata")


class KnowledgeGraph(BaseModel):
    nodes: List[GraphNode] = Field(default_factory=list, description="Nodes in the knowledge graph")
    edges: List[GraphEdge] = Field(default_factory=list, description="Edges in the knowledge graph")


# --- Module 4: Dependency Graph Models ---

class DependencyGraph(BaseModel):
    adjacency_list: Dict[str, List[str]] = Field(default_factory=dict, description="Adjacency list of modules/dependencies")
    mermaid: str = Field("", description="Mermaid.js representation of the dependency graph")
    graphviz: str = Field("", description="Graphviz DOT representation of the dependency graph")


# --- Module 5: Prompt Package Models ---

class PromptPackage(BaseModel):
    type: str = Field(..., description="Type of prompt: readme, architecture, folder, api")
    content: Dict[str, Any] = Field(..., description="Structured JSON content for prompt context")

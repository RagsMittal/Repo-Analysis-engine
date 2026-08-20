from pathlib import Path
from typing import Dict, List, Any, Optional
from backend.models.schemas import (
    RepositoryMetadata, StaticAnalysis, KnowledgeGraph, DependencyGraph, PromptPackage
)

class PromptBuilder:
    def __init__(self, metadata: RepositoryMetadata, analysis: StaticAnalysis, kg: KnowledgeGraph, dg: DependencyGraph):
        self.metadata = metadata
        self.analysis = analysis
        self.kg = kg
        self.dg = dg

    def build_package(self, prompt_type: str) -> PromptPackage:
        """
        Generates a PromptPackage containing structured context for downstream LLM calls.
        Supported types: 'readme', 'architecture', 'folder', 'api', 'markdown'.
        """
        prompt_type = prompt_type.lower()
        if prompt_type == "readme":
            content = self._build_readme_context()
        elif prompt_type == "architecture":
            content = self._build_architecture_context()
        elif prompt_type == "folder":
            content = self._build_folder_context()
        elif prompt_type == "api":
            content = self._build_api_context()
        elif prompt_type == "markdown":
            content = self._build_markdown_context()
        else:
            raise ValueError(f"Unsupported prompt package type: {prompt_type}")

        return PromptPackage(type=prompt_type, content=content)

    def _build_readme_context(self) -> Dict[str, Any]:
        features = []
        if self.metadata.dockerized:
            features.append("Dockerized deployment")
        if self.metadata.ci_cd:
            features.append(f"CI/CD active ({', '.join(self.metadata.ci_cd)})")
        if self.metadata.build_system:
            features.append(f"Build system: {self.metadata.build_system}")
        if self.metadata.package_manager:
            features.append(f"Package manager: {self.metadata.package_manager}")
        
        return {
            "repo_name": self.metadata.repo_name,
            "branch": self.metadata.git_branch,
            "commit": self.metadata.git_commit,
            "languages": self.metadata.languages,
            "frameworks": self.metadata.frameworks,
            "features": features,
            "statistics": self.metadata.stats
        }

    def _build_architecture_context(self) -> Dict[str, Any]:
        # Main modules list
        main_modules = []
        for mod in self.analysis.modules:
            main_modules.append({
                "name": mod.name,
                "file_path": mod.file_path,
                "imports": mod.imports,
                "exports": mod.exports,
                "relationships": mod.relationships
            })

        # Services / Databases
        services = {
            "api_routes_count": len(self.analysis.api_routes),
            "database_orm": self.analysis.database.orm,
            "database_models": [m.model_name for m in self.analysis.database.models]
        }

        # Knowledge Graph & Dependency Graph summaries
        return {
            "knowledge_graph": {
                "nodes_count": len(self.kg.nodes),
                "edges_count": len(self.kg.edges),
                "nodes": [n.model_dump() for n in self.kg.nodes],
                "edges": [e.model_dump() for e in self.kg.edges]
            },
            "dependency_graph": {
                "adjacency_list": self.dg.adjacency_list,
                "mermaid": self.dg.mermaid,
                "graphviz": self.dg.graphviz
            },
            "main_modules": main_modules,
            "services": services
        }

    def _build_folder_context(self) -> Dict[str, Any]:
        # Group codebase info by folder path
        folders = {}
        
        # Helper to get parent folder path relative to repo root
        def get_folder_path(file_path_str: str) -> str:
            path = Path(file_path_str)
            if len(path.parts) <= 1:
                return "."
            return str(path.parent.as_posix())

        # Group classes
        for cls in self.analysis.classes:
            f_path = get_folder_path(cls.file_path)
            if f_path not in folders:
                folders[f_path] = {"files": set(), "classes": [], "functions": [], "api_routes": []}
            folders[f_path]["files"].add(cls.file_path)
            folders[f_path]["classes"].append({
                "name": cls.name,
                "file": cls.file_path,
                "parent_classes": cls.parent_classes,
                "methods": cls.methods
            })

        # Group functions
        for func in self.analysis.functions:
            f_path = get_folder_path(func.file_path)
            if f_path not in folders:
                folders[f_path] = {"files": set(), "classes": [], "functions": [], "api_routes": []}
            folders[f_path]["files"].add(func.file_path)
            folders[f_path]["functions"].append({
                "name": func.name,
                "file": func.file_path,
                "signature": func.signature,
                "visibility": func.visibility,
                "docstring": func.docstring
            })

        # Group api routes
        for route in self.analysis.api_routes:
            f_path = get_folder_path(route.file_path)
            if f_path not in folders:
                folders[f_path] = {"files": set(), "classes": [], "functions": [], "api_routes": []}
            folders[f_path]["files"].add(route.file_path)
            folders[f_path]["api_routes"].append({
                "route": route.route,
                "method": route.http_method,
                "handler": route.handler,
                "file": route.file_path
            })

        # Convert sets to sorted lists for JSON serialization
        final_folders = {}
        for f_path, data in folders.items():
            final_folders[f_path] = {
                "files": sorted(list(data["files"])),
                "classes": data["classes"],
                "functions": data["functions"],
                "api_routes": data["api_routes"]
            }

        return {
            "folders": final_folders
        }

    def _build_api_context(self) -> Dict[str, Any]:
        routes = []
        for route in self.analysis.api_routes:
            routes.append({
                "route": route.route,
                "http_method": route.http_method,
                "handler": route.handler,
                "parameters": [p.model_dump() for p in route.parameters],
                "file_path": route.file_path
            })

        models = []
        for model in self.analysis.database.models:
            models.append({
                "name": model.model_name,
                "fields": [f.model_dump() for f in model.fields],
                "relationships": [r.model_dump() for r in model.relationships]
            })

        # Detect potential authentication
        auth_detected = False
        auth_mechanisms = []
        for mod in self.analysis.modules:
            for imp in mod.imports:
                if any(k in imp.lower() for k in ["jwt", "oauth", "auth", "passport", "cognito", "firebase-admin", "session"]):
                    auth_detected = True
                    auth_mechanisms.append(imp)

        # Scan config files or environment variables for auth keys
        for var in self.analysis.configuration.environment_variables:
            if any(k in var.lower() for k in ["jwt", "secret", "auth", "password", "token", "key"]):
                auth_detected = True
                auth_mechanisms.append(f"Env: {var}")

        return {
            "routes": routes,
            "models": models,
            "authentication": {
                "detected": auth_detected,
                "indicators": sorted(list(set(auth_mechanisms)))
            }
        }

    def _build_markdown_context(self) -> Dict[str, Any]:
        lines = []
        lines.append(f"# Repository Analysis Context: {self.metadata.repo_name}\n")
        lines.append("This document contains a structured analysis of the repository to provide context for an LLM to generate documentation or perform codebase tasks.\n")
        
        # 1. Metadata
        lines.append("## 1. Repository Metadata")
        lines.append(f"- **Repository Name**: {self.metadata.repo_name}")
        lines.append(f"- **Git Branch**: {self.metadata.git_branch or 'None'}")
        lines.append(f"- **Git Commit**: {self.metadata.git_commit or 'None'}")
        lines.append(f"- **Package Manager**: {self.metadata.package_manager or 'None'}")
        lines.append(f"- **Build System**: {self.metadata.build_system or 'None'}")
        lines.append(f"- **Dockerized**: {'Yes' if self.metadata.dockerized else 'No'}")
        lines.append(f"- **CI/CD Integrations**: {', '.join(self.metadata.ci_cd) if self.metadata.ci_cd else 'None'}")
        
        langs = ", ".join(f"{l} ({p}%)" for l, p in self.metadata.languages.items())
        lines.append(f"- **Languages**: {langs or 'None'}")
        lines.append(f"- **Detected Frameworks**: {', '.join(self.metadata.frameworks) if self.metadata.frameworks else 'None'}")
        lines.append("- **Stats**:")
        lines.append(f"  - Total Files: {self.metadata.stats.get('total_files', 0)}")
        lines.append(f"  - Total Directories: {self.metadata.stats.get('total_directories', 0)}")
        lines.append(f"  - Total Lines of Code: {self.metadata.stats.get('total_lines_of_code', 0)}\n")

        # 2. Directory Tree
        lines.append("## 2. Directory Structure")
        lines.append("```text")
        
        def print_tree(node, indent=""):
            tree_str = f"{indent}{'📁' if node['type'] == 'directory' else '📄'} {node['name']}\n"
            if node['type'] == 'directory' and node.get('children'):
                if len(indent) // 2 < 3:
                    for child in node['children']:
                        tree_str += print_tree(child, indent + "  ")
                else:
                    tree_str += f"{indent}  ... (truncated)\n"
            return tree_str
            
        if hasattr(self.metadata.directory_tree, "model_dump"):
            tree_dict = self.metadata.directory_tree.model_dump()
        elif hasattr(self.metadata.directory_tree, "dict"):
            tree_dict = self.metadata.directory_tree.dict()
        else:
            tree_dict = self.metadata.directory_tree
            
        lines.append(print_tree(tree_dict).strip())
        lines.append("```\n")

        # 3. Architecture & Dependencies
        lines.append("## 3. Architecture & Dependencies")
        lines.append("The following Mermaid diagram visualizes the dependency graph between modules:")
        lines.append("```mermaid")
        lines.append(self.dg.mermaid.strip())
        lines.append("```\n")

        # 4. API Endpoints
        lines.append("## 4. API Endpoints")
        if self.analysis.api_routes:
            lines.append("| Method | Route | Handler | Parameters | File |")
            lines.append("|---|---|---|---|---|")
            for route in self.analysis.api_routes:
                params_str = ", ".join(f"{p.name}{f': {p.type_annotation}' if p.type_annotation else ''}" for p in route.parameters)
                lines.append(f"| {route.http_method} | `{route.route}` | `{route.handler}` | `{params_str or '-'}` | `{route.file_path}` |")
        else:
            lines.append("No API routes detected.")
        lines.append("")

        # 5. Database Schema & ORM Models
        lines.append("## 5. Database Schema & ORM Models")
        lines.append(f"**ORM**: {self.analysis.database.orm or 'None'}\n")
        if self.analysis.database.models:
            for model in self.analysis.database.models:
                lines.append(f"### class `{model.model_name}`")
                fields_str = ", ".join(f"{f.name} ({f.type})" for f in model.fields)
                lines.append(f"- **Fields**: {fields_str or 'None'}")
                if model.relationships:
                    rels_str = ", ".join(f"{r.type} ➔ {r.target_model}" for r in model.relationships)
                    lines.append(f"- **Relationships**: {rels_str}")
                lines.append("")
        else:
            lines.append("No database ORM models detected.\n")

        # 6. Static Analysis Elements
        lines.append("## 6. Static Analysis Elements")
        
        # Classes
        lines.append("### Classes")
        if self.analysis.classes:
            for cls in self.analysis.classes:
                parents = f" (inherits {', '.join(cls.parent_classes)})" if cls.parent_classes else ""
                lines.append(f"- **`{cls.name}`**{parents} in `{cls.file_path}`")
                if cls.methods:
                    lines.append(f"  - Methods: `{', '.join(cls.methods)}`")
        else:
            lines.append("No classes detected.")
        lines.append("")

        # Functions
        lines.append("### Functions & Methods")
        if self.analysis.functions:
            for func in self.analysis.functions:
                lines.append(f"- **`{func.signature}`** in `{func.file_path}`")
                lines.append(f"  - Visibility: `{func.visibility}`")
                if func.docstring:
                    doc = func.docstring.replace("\n", " ")
                    lines.append(f"  - Docstring: *\"{doc.strip()}\"*")
        else:
            lines.append("No standalone functions detected.")
        lines.append("")

        # 7. Configurations
        lines.append("## 7. Configuration Details")
        conf = self.analysis.configuration
        lines.append(f"- **Docker Compose Services**: {', '.join(conf.compose) if conf.compose else 'None'}")
        lines.append(f"- **GitHub Actions Workflows**: {', '.join(w.get('name', 'CI') for w in conf.github_actions) if conf.github_actions else 'None'}")
        lines.append(f"- **Makefile Targets**: {', '.join(conf.makefiles) if conf.makefiles else 'None'}")
        lines.append(f"- **Linting Tools**: {', '.join(conf.linting) if conf.linting else 'None'}")
        lines.append(f"- **Formatting Tools**: {', '.join(conf.formatting) if conf.formatting else 'None'}")
        if conf.environment_variables:
            lines.append("- **Environment Variables Used in Code**:")
            for var in conf.environment_variables:
                lines.append(f"  - `{var}`")
        lines.append("")

        # 8. Knowledge Graph Summary
        lines.append("## 8. Knowledge Graph Summary")
        lines.append(f"- **Total Nodes**: {len(self.kg.nodes)}")
        lines.append(f"- **Total Edges**: {len(self.kg.edges)}")
        
        node_types = {}
        for n in self.kg.nodes:
            node_types[n.type] = node_types.get(n.type, 0) + 1
        lines.append("- **Node Types Distribution**:")
        for t, c in node_types.items():
            lines.append(f"  - {t}: {c}")

        return {"markdown": "\n".join(lines)}

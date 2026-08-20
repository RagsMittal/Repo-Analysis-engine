import os
from pathlib import Path
from typing import Dict, List, Any, Optional

from backend.models.schemas import StaticAnalysis, DatabaseInfo, ConfigurationInfo
from backend.analyzer.python import PythonASTAnalyzer
from backend.analyzer.javascript import JavaScriptAnalyzer
from backend.analyzer.java import JavaAnalyzer
from backend.analyzer.rust import RustAnalyzer
from backend.analyzer.config import ConfigurationParser

IGNORED_DIRS = {
    "node_modules", "dist", "build", "target", ".git", "__pycache__",
    "tests", "test", "benchmarks", "docs", "venv", ".venv", ".vscode", ".idea"
}

class StaticAnalysisEngine:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path
        self.python_analyzer = PythonASTAnalyzer(repo_path)
        self.js_analyzer = JavaScriptAnalyzer(repo_path)
        self.java_analyzer = JavaAnalyzer(repo_path)
        self.rust_analyzer = RustAnalyzer(repo_path)
        self.config_parser = ConfigurationParser(repo_path)

    def analyze(self) -> StaticAnalysis:
        """
        Walks the repository, performs static analysis on each supported code file,
        gathers configuration details, and resolves module relationships.
        """
        if not self.repo_path.exists() or not self.repo_path.is_dir():
            raise ValueError(f"Path does not exist or is not a directory: {self.repo_path}")

        classes = []
        functions = []
        modules = []
        api_routes = []
        db_models = []
        orms = set()

        # Walk repository and analyze supported files
        for root, dirs, files in os.walk(self.repo_path):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]

            for file in files:
                file_path = Path(root) / file
                ext = file_path.suffix.lower()

                result = None
                if ext == ".py":
                    result = self.python_analyzer.analyze_file(file_path)
                elif ext in {".js", ".jsx", ".ts", ".tsx", ".prisma"} or file_path.name == "schema.prisma":
                    result = self.js_analyzer.analyze_file(file_path)
                elif ext == ".java":
                    result = self.java_analyzer.analyze_file(file_path)
                elif ext == ".rs":
                    result = self.rust_analyzer.analyze_file(file_path)

                if result:
                    classes.extend(result.get("classes", []))
                    functions.extend(result.get("functions", []))
                    if result.get("module"):
                        modules.append(result["module"])
                    api_routes.extend(result.get("api_routes", []))
                    db_models.extend(result.get("db_models", []))
                    if result.get("orm"):
                        orms.add(result["orm"])

        # Parse overall configuration
        config_data = self.config_parser.analyze()
        configuration = ConfigurationInfo(
            environment_variables=config_data.get("environment_variables", []),
            docker=config_data.get("docker", {}),
            github_actions=config_data.get("github_actions", []),
            makefiles=config_data.get("makefiles", []),
            compose=config_data.get("compose", []),
            linting=config_data.get("linting", []),
            formatting=config_data.get("formatting", [])
        )

        # Build DatabaseInfo
        detected_orm = list(orms)[0] if len(orms) == 1 else "Multiple" if len(orms) > 1 else None
        
        # If prisma schema was detected, it sets orm to Prisma
        database_info = DatabaseInfo(
            orm=detected_orm,
            models=db_models
        )

        # Resolve relationships for modules (dependency mapping)
        # e.g., if Module A imports Module B, set relationship
        module_names = {m.name: m for m in modules}
        for m in modules:
            relations = []
            for imp in m.imports:
                # Resolve sub-imports e.g., 'app.models' -> 'models'
                parts = imp.split(".")
                for part in parts:
                    if part in module_names and part != m.name:
                        relations.append(f"imports:{part}")
            m.relationships = sorted(list(set(relations)))

        return StaticAnalysis(
            classes=classes,
            functions=functions,
            modules=modules,
            api_routes=api_routes,
            database=database_info,
            configuration=configuration
        )

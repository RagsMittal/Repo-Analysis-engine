import os
import re
from pathlib import Path
from typing import Dict, List, Any, Optional

class ConfigurationParser:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path

    def analyze(self) -> Dict[str, Any]:
        """
        Scans configuration files and repository files to gather configuration info:
        - Env variables
        - Docker configuration
        - GitHub Actions
        - Makefiles
        - Docker Compose
        - Linting configs
        - Formatting configs
        """
        env_vars = set()
        docker_info = {}
        github_actions = []
        makefile_targets = []
        compose_services = []
        linting = []
        formatting = []

        # 1. Environment variables detection from .env files
        for env_file in self.repo_path.glob(".env*"):
            if env_file.is_file() and env_file.name != ".env.vault":
                try:
                    content = env_file.read_text(encoding="utf-8", errors="ignore")
                    # Match e.g., DATABASE_URL=mongodb://... or PORT = 8080
                    vars_in_file = re.findall(r'^[A-Za-z_][A-Za-z0-9_]*\s*=', content, re.MULTILINE)
                    for v in vars_in_file:
                        env_vars.add(v.split("=")[0].strip())
                except Exception:
                    pass

        # 2. Environment variables from codebase search
        # Scan python, JS/TS, java, rust code files for env usage
        code_exts = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".rs"}
        for root, dirs, files in os_walk_helper(self.repo_path):
            for file in files:
                file_path = Path(root) / file
                if file_path.suffix in code_exts:
                    try:
                        content = file_path.read_text(encoding="utf-8", errors="ignore")
                        # process.env.VAR
                        js_vars = re.findall(r'process\.env\.([A-Za-z_][A-Za-z0-9_]*)', content)
                        # os.environ.get("VAR") or os.environ["VAR"]
                        py_vars1 = re.findall(r'os\.environ\.get\(\s*[\'"]([A-Za-z_][A-Za-z0-9_]*)[\'"]', content)
                        py_vars2 = re.findall(r'os\.environ\[\s*[\'"]([A-Za-z_][A-Za-z0-9_]*)[\'"]\]', content)
                        # System.getenv("VAR")
                        java_vars = re.findall(r'System\.getenv\(\s*[\'"]([A-Za-z_][A-Za-z0-9_]*)[\'"]\)', content)
                        # env::var("VAR")
                        rust_vars = re.findall(r'env::var\(\s*[\'"]([A-Za-z_][A-Za-z0-9_]*)[\'"]\)', content)
                        
                        for v in js_vars + py_vars1 + py_vars2 + java_vars + rust_vars:
                            env_vars.add(v)
                    except Exception:
                        pass

        # 3. Docker configuration
        dockerfile = self.repo_path / "Dockerfile"
        if dockerfile.exists() and dockerfile.is_file():
            try:
                content = dockerfile.read_text(encoding="utf-8")
                base_image = "unknown"
                ports = []
                # FROM python:3.9-slim
                from_match = re.search(r'^FROM\s+(\S+)', content, re.MULTILINE | re.IGNORECASE)
                if from_match:
                    base_image = from_match.group(1)
                # EXPOSE 8000
                expose_matches = re.findall(r'^EXPOSE\s+(\d+)', content, re.MULTILINE | re.IGNORECASE)
                ports = [int(p) for p in expose_matches]
                
                docker_info = {
                    "base_image": base_image,
                    "exposed_ports": ports
                }
            except Exception:
                docker_info = {"present": True}
        
        # 4. GitHub Actions
        workflows_dir = self.repo_path / ".github" / "workflows"
        if workflows_dir.exists() and workflows_dir.is_dir():
            for workflow_file in workflows_dir.glob("*.y*ml"):
                if workflow_file.is_file():
                    try:
                        content = workflow_file.read_text(encoding="utf-8")
                        name_match = re.search(r'^name:\s*(.+)', content, re.MULTILINE)
                        wf_name = name_match.group(1).strip() if name_match else workflow_file.name
                        # simple trigger scan
                        on_push = "push:" in content
                        on_pr = "pull_request:" in content
                        github_actions.append({
                            "name": wf_name,
                            "file": workflow_file.name,
                            "triggers": [t for t, active in [("push", on_push), ("pull_request", on_pr)] if active]
                        })
                    except Exception:
                        pass

        # 5. Makefiles
        makefile = self.repo_path / "Makefile"
        if makefile.exists() and makefile.is_file():
            try:
                content = makefile.read_text(encoding="utf-8")
                # e.g., build:
                # or test: lint
                targets = re.findall(r'^([A-Za-z0-9_-]+)\s*:', content, re.MULTILINE)
                # Filter out standard .PHONY
                makefile_targets = [t for t in targets if t != ".PHONY"]
            except Exception:
                pass

        # 6. Docker Compose
        for compose_file in ["docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml"]:
            c_file = self.repo_path / compose_file
            if c_file.exists() and c_file.is_file():
                try:
                    content = c_file.read_text(encoding="utf-8")
                    # Basic extraction of service names: looking for service blocks
                    # services:
                    #   web:
                    #     image: ...
                    #   db:
                    #     image: ...
                    services_start = content.find("services:")
                    if services_start != -1:
                        # Scan lines below services: with indent
                        lines = content[services_start:].splitlines()
                        # Find base indentation
                        base_indent = -1
                        for line in lines[1:]:
                            stripped = line.lstrip()
                            if not stripped or stripped.startswith("#"):
                                continue
                            indent = len(line) - len(stripped)
                            if base_indent == -1:
                                base_indent = indent
                            elif indent < base_indent:
                                # We left the services block
                                break
                            
                            # If it matches service_name:
                            # It has exactly base_indent spaces and ends with :
                            if indent == base_indent and stripped.endswith(":") and not stripped.startswith("-"):
                                service_name = stripped[:-1].strip()
                                compose_services.append(service_name)
                except Exception:
                    pass

        # 7. Linting & Formatting tools
        # Linting files check
        lint_files = {
            ".eslintrc": "ESLint", ".eslintrc.js": "ESLint", ".eslintrc.json": "ESLint",
            ".eslintrc.yaml": "ESLint", ".eslintrc.yml": "ESLint", "eslint.config.js": "ESLint",
            "ruff.toml": "Ruff", ".ruff.toml": "Ruff", ".flake8": "Flake8",
            "pylintrc": "Pylint", ".pylintrc": "Pylint"
        }
        # Formatting files check
        format_files = {
            ".prettierrc": "Prettier", ".prettierrc.js": "Prettier", ".prettierrc.json": "Prettier",
            ".prettierrc.yaml": "Prettier", ".prettierrc.yml": "Prettier", "prettier.config.js": "Prettier",
            "rustfmt.toml": "Rustfmt", ".rustfmt.toml": "Rustfmt",
            "pyproject.toml": "Black" # If black is mentioned
        }

        # Check in pyproject.toml
        pyproject = self.repo_path / "pyproject.toml"
        if pyproject.exists() and pyproject.is_file():
            try:
                py_content = pyproject.read_text(encoding="utf-8")
                if "[tool.ruff]" in py_content:
                    linting.append("Ruff (pyproject.toml)")
                if "[tool.black]" in py_content:
                    formatting.append("Black (pyproject.toml)")
                if "[tool.poetry]" in py_content:
                    # just build tool
                    pass
            except Exception:
                pass

        # Check package.json for eslint/prettier
        pkg_json = self.repo_path / "package.json"
        if pkg_json.exists() and pkg_json.is_file():
            try:
                pkg_content = pkg_json.read_text(encoding="utf-8")
                if "eslint" in pkg_content:
                    linting.append("ESLint (package.json)")
                if "prettier" in pkg_content:
                    formatting.append("Prettier (package.json)")
            except Exception:
                pass

        for file in self.repo_path.glob("**/*"):
            # Avoid traversing ignored directories
            if any(part in file.parts for part in {"node_modules", "dist", "build", "target", ".git", "__pycache__"}):
                continue
            if file.is_file():
                if file.name in lint_files:
                    linting.append(lint_files[file.name])
                if file.name in format_files:
                    formatting.append(format_files[file.name])

        return {
            "environment_variables": sorted(list(env_vars)),
            "docker": docker_info,
            "github_actions": github_actions,
            "makefiles": makefile_targets,
            "compose": compose_services,
            "linting": sorted(list(set(linting))),
            "formatting": sorted(list(set(formatting)))
        }

def os_walk_helper(repo_path: Path):
    """
    Traverses repository path, avoiding ignored directories.
    """
    ignored = {"node_modules", "dist", "build", "target", ".git", "__pycache__"}
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ignored]
        yield root, dirs, files

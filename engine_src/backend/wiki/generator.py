import os
import httpx
from pathlib import Path
from typing import List, Dict, Any
from backend.models.schemas import RepositoryMetadata, StaticAnalysis, KnowledgeGraph, DependencyGraph

LM_STUDIO_URL = "http://localhost:1234/v1"

def get_active_model() -> str:
    """Queries LM Studio to find the active loaded model, prioritizing gpt-oss-20b if available."""
    try:
        res = httpx.get(f"{LM_STUDIO_URL}/models", timeout=2.0)
        if res.status_code == 200:
            data = res.json()
            if "data" in data and len(data["data"]) > 0:
                # Prioritise the user's gpt-oss-20b if it is in the list
                for m in data["data"]:
                    m_id = m.get("id", "")
                    if "gpt-oss-20b" in m_id.lower() or "gpt-oss" in m_id.lower():
                        return m_id
                # Fallback to the first available model
                return data["data"][0]["id"]
    except Exception:
        pass
    return "openai/gpt-oss-20b"

def query_lm_studio(system_prompt: str, user_prompt: str, model_name: str) -> str:
    """Sends a completion request to local LM Studio."""
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.2
    }
    res = httpx.post(f"{LM_STUDIO_URL}/chat/completions", json=payload, timeout=60.0)
    if res.status_code == 200:
        data = res.json()
        return data["choices"][0]["message"]["content"]
    else:
        raise Exception(f"LM Studio returned status {res.status_code}: {res.text}")

def generate_wiki(repo_path: Path, metadata: RepositoryMetadata, analysis: StaticAnalysis, kg: KnowledgeGraph, dg: DependencyGraph) -> List[str]:
    """
    Generates a 5-page markdown wiki inside the repository's docs/wiki/ directory.
    Queries the local LM Studio model to write detailed explanations.
    """
    wiki_dir = repo_path / "docs" / "wiki"
    wiki_dir.mkdir(parents=True, exist_ok=True)

    written_files = []
    
    # 1. Resolve directory tree representation
    def print_tree(node, indent=""):
        tree_str = f"{indent}{'📁' if node['type'] == 'directory' else '📄'} {node['name']}\n"
        if node['type'] == 'directory' and node.get('children'):
            if len(indent) // 2 < 3:
                for child in node['children']:
                    tree_str += print_tree(child, indent + "  ")
            else:
                tree_str += f"{indent}  ... (truncated)\n"
        return tree_str

    tree_dict = metadata.directory_tree
    if hasattr(tree_dict, "model_dump"):
        tree_dict = tree_dict.model_dump()
    elif hasattr(tree_dict, "dict"):
        tree_dict = tree_dict.dict()
    tree_str = print_tree(tree_dict).strip()

    # Try querying local AI model
    ai_enabled = False
    model_name = "gpt-oss-20b"
    try:
        model_name = get_active_model()
        # Ping to check if LM Studio completions endpoint is up
        test_res = httpx.get(f"{LM_STUDIO_URL}/models", timeout=2.0)
        if test_res.status_code == 200:
            ai_enabled = True
    except Exception:
        ai_enabled = False

    system_prompt = "You are a professional software technical writer. Generate a comprehensive, beautiful codebase wiki in Markdown format. Ground all details in the provided codebase facts."

    # --- PAGE 1: Home.md ---
    if ai_enabled:
        try:
            user_prompt = f"""
Write the Home.md wiki home page for the repository "{metadata.repo_name}".
Provide:
- A welcoming introduction explaining the codebase.
- A neat Markdown table of the language distribution: {metadata.languages}
- A list of detected frameworks: {metadata.frameworks}
- An overview of git branch "{metadata.git_branch}" and commit "{metadata.git_commit}".
- A link index pointing to:
  - `[Architecture & Directory Structure](Architecture.md)`
  - `[API Reference Catalog](API_Reference.md)`
  - `[Database Schema & Models](Database_Schema.md)`
  - `[Modules, Classes & Functions](Modules.md)`

Write the output in clean Markdown. Start directly with the "# [Repo Name] - Codebase Wiki" title.
"""
            home_content = query_lm_studio(system_prompt, user_prompt, model_name)
        except Exception:
            ai_enabled = False # fallback

    if not ai_enabled:
        home_content = f"""# {metadata.repo_name} - Codebase Wiki (Static Fallback)

Welcome to the living developer documentation for **{metadata.repo_name}**. This documentation is automatically generated from the active source code, dependencies, and configuration.

## Repository Overview
- **Git Branch:** `{metadata.git_branch or 'None'}`
- **Git Commit:** `{metadata.git_commit or 'None'}`
- **Package Manager:** `{metadata.package_manager or 'None'}`
- **Build System:** `{metadata.build_system or 'None'}`
- **Dockerized:** `{"Yes" if metadata.dockerized else "No"}`

### Language Composition
{chr(10).join(f"- **{lang}**: {pct}%" for lang, pct in metadata.languages.items())}

### Detected Frameworks / Libraries
{chr(10).join(f"- {fw}" for fw in metadata.frameworks) if metadata.frameworks else "None detected."}

## Documentation Index
- 📊 **[Architecture & Directory Structure](Architecture.md)**
- 🔌 **[API Reference Catalog](API_Reference.md)**
- 🗄️ **[Database Schema & Models](Database_Schema.md)**
- 📦 **[Modules, Classes & Functions](Modules.md)**
"""
    (wiki_dir / "Home.md").write_text(home_content, encoding="utf-8")
    written_files.append("docs/wiki/Home.md")

    # --- PAGE 2: Architecture.md ---
    if ai_enabled:
        try:
            modules_list = chr(10).join(f"- Module `{m.name}`: imports={m.imports}, exports={m.exports}" for m in analysis.modules)
            user_prompt = f"""
Write the Architecture.md wiki page for the repository "{metadata.repo_name}".
Here are the codebase details:
- Module Dependency Graph (Mermaid):
```mermaid
{dg.mermaid.strip()}
```
- Directory Structure:
```text
{tree_str}
```
- Internal Modules list:
{modules_list}

Write a detailed explanation of the module relationships, explain the file hierarchy, describe how the modules depend on each other, and document the import/export boundaries.
Include the Mermaid graph under a section, and the Directory Tree code block under another. Include a link "[⬅ Back to Home](Home.md)" at the bottom.
"""
            architecture_content = query_lm_studio(system_prompt, user_prompt, model_name)
        except Exception:
            ai_enabled = False

    if not ai_enabled:
        architecture_content = f"""# Architecture & Directory Structure (Static Fallback)

## Visual Dependency Graph
```mermaid
{dg.mermaid.strip()}
```

## Directory Tree
```text
{tree_str}
```

## Internal Module Dependencies
| Module | Imports | Exports |
|---|---|---|
{chr(10).join(f"| `{m.name}` | {', '.join(f'`{i}`' for i in m.imports) if m.imports else '-'} | {', '.join(f'`{e}`' for e in m.exports) if m.exports else '-'} |" for m in analysis.modules)}

---
[⬅ Back to Home](Home.md)
"""
    (wiki_dir / "Architecture.md").write_text(architecture_content, encoding="utf-8")
    written_files.append("docs/wiki/Architecture.md")

    # --- PAGE 3: API_Reference.md ---
    if ai_enabled:
        try:
            routes_list = []
            for route in analysis.api_routes:
                params = ", ".join(f"{p.name} ({p.type_annotation or 'any'})" for p in route.parameters)
                routes_list.append(f"- Route: `{route.http_method} {route.route}` handler=`{route.handler}` params=[{params}] file=`{route.file_path}`")
            routes_str = chr(10).join(routes_list)

            user_prompt = f"""
Write the API_Reference.md wiki page cataloging all web routes and API endpoints for "{metadata.repo_name}".
Here are the routes detected:
{routes_str or "No routes detected."}

Write a clean Markdown reference guide. Organize them clearly, describe parameters, and document path variables. Explain standard REST practices used here.
Include a link "[⬅ Back to Home](Home.md)" at the bottom.
"""
            api_content = query_lm_studio(system_prompt, user_prompt, model_name)
        except Exception:
            ai_enabled = False

    if not ai_enabled:
        api_rows = []
        for route in analysis.api_routes:
            params_str = ", ".join(f"{p.name}{f': {p.type_annotation}' if p.type_annotation else ''}" for p in route.parameters)
            api_rows.append(f"| `{route.http_method}` | `{route.route}` | `{route.handler}` | `{params_str or '-'}` | `{route.file_path}` |")
        api_content = f"""# API Reference Catalog (Static Fallback)

{"| HTTP Method | Route | Handler | Parameters | File |" + chr(10) + "|---|---|---|---|---|" + chr(10) + chr(10).join(api_rows) if api_rows else "No API routes detected in the repository."}

---
[⬅ Back to Home](Home.md)
"""
    (wiki_dir / "API_Reference.md").write_text(api_content, encoding="utf-8")
    written_files.append("docs/wiki/API_Reference.md")

    # --- PAGE 4: Database_Schema.md ---
    if ai_enabled:
        try:
            models_list = []
            for model in analysis.database.models:
                fields = ", ".join(f"{f.name} ({f.type})" for f in model.fields)
                rels = ", ".join(f"{r.type} to {r.target_model}" for r in model.relationships)
                models_list.append(f"- Model `{model.model_name}`: fields=[{fields}] relations=[{rels}]")
            models_str = chr(10).join(models_list)

            user_prompt = f"""
Write the Database_Schema.md wiki page cataloging the database layout and ORM models for "{metadata.repo_name}".
ORM system: {analysis.database.orm or "None"}
Models:
{models_str or "No models detected."}

Write a detailed schema reference explaining database entity relationships, model constraints, and relationships.
Include a link "[⬅ Back to Home](Home.md)" at the bottom.
"""
            db_content = query_lm_studio(system_prompt, user_prompt, model_name)
        except Exception:
            ai_enabled = False

    if not ai_enabled:
        models_content = []
        for model in analysis.database.models:
            fields_str = chr(10).join(f"  - `{f.name}` ({f.type})" for f in model.fields)
            rels_str = chr(10).join(f"  - {r.type} ➔ `{r.target_model}`" for r in model.relationships) if model.relationships else "  - None"
            models_content.append(f"### class `{model.model_name}`\n- **Fields:**\n{fields_str}\n- **Relationships:**\n{rels_str}\n")
        models_joined = "\n".join(models_content)
        db_content = f"""# Database Schema & Models (Static Fallback)

**ORM System:** `{analysis.database.orm or 'None detected'}`

{models_joined if models_joined else "No database ORM schemas or models detected."}

---
[⬅ Back to Home](Home.md)
"""
    (wiki_dir / "Database_Schema.md").write_text(db_content, encoding="utf-8")
    written_files.append("docs/wiki/Database_Schema.md")

    # --- PAGE 5: Modules.md ---
    if ai_enabled:
        try:
            classes_list = []
            for cls in analysis.classes:
                classes_list.append(f"- Class `{cls.name}` (inherits={cls.parent_classes}) methods={cls.methods} file=`{cls.file_path}`")
            
            funcs_list = []
            for func in analysis.functions:
                funcs_list.append(f"- Function `{func.signature}` (visibility={func.visibility}) file=`{func.file_path}` docstring=\"{func.docstring or ''}\"")

            user_prompt = f"""
Write the Modules.md wiki page cataloging all classes and standalone functions in "{metadata.repo_name}".
Codebase Classes:
{chr(10).join(classes_list) if classes_list else "None"}
Codebase Functions:
{chr(10).join(funcs_list) if funcs_list else "None"}

Write a detailed reference listing classes, parent inheritances, class methods, and standalone functions. Incorporate docstrings where provided to explain core behaviors.
Include a link "[⬅ Back to Home](Home.md)" at the bottom.
"""
            modules_content = query_lm_studio(system_prompt, user_prompt, model_name)
        except Exception:
            ai_enabled = False

    if not ai_enabled:
        classes_content = []
        for cls in analysis.classes:
            parents = f" (inherits {', '.join(cls.parent_classes)})" if cls.parent_classes else ""
            classes_content.append(f"- **`{cls.name}`**{parents} in `{cls.file_path}`" + (f"\n  - Methods: `{', '.join(cls.methods)}`" if cls.methods else ""))

        funcs_content = []
        for func in analysis.functions:
            doc = f"\n  - Docstring: *\"{func.docstring.strip()}\"*" if func.docstring else ""
            funcs_content.append(f"- **`{func.signature}`** in `{func.file_path}` (visibility: `{func.visibility}`){doc}")

        modules_content = f"""# Modules, Classes & Functions (Static Fallback)

## Classes
{chr(10).join(classes_content) if classes_content else "No classes detected."}

## Standalone Functions
{chr(10).join(funcs_content) if funcs_content else "No freestanding functions detected."}

---
[⬅ Back to Home](Home.md)
"""
    (wiki_dir / "Modules.md").write_text(modules_content, encoding="utf-8")
    written_files.append("docs/wiki/Modules.md")

    return written_files

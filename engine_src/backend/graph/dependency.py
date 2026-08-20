from pathlib import Path
from typing import Dict, List, Any, Optional
from backend.models.schemas import (
    RepositoryMetadata, StaticAnalysis, DependencyGraph
)

def build_dependency_graph(metadata: RepositoryMetadata, analysis: StaticAnalysis) -> DependencyGraph:
    """
    Constructs a Dependency Graph from repository metadata and static analysis.
    Supports internal module dependencies and external dependencies.
    """
    adjacency_list = {}
    
    # 1. Collect all internal modules
    internal_module_names = {mod.name for mod in analysis.modules}
    internal_module_paths = {mod.file_path: mod.name for mod in analysis.modules}

    # Initialize adjacency list for internal modules
    for mod in analysis.modules:
        adjacency_list[mod.name] = []

    # Populate internal module dependencies
    for mod in analysis.modules:
        # Check imports
        for imp in mod.imports:
            parts = imp.split(".")
            for part in parts:
                if part in internal_module_names and part != mod.name:
                    if part not in adjacency_list[mod.name]:
                        adjacency_list[mod.name].append(part)

    # 2. Add external frameworks/libraries as dependencies if requested
    # Let's map external dependencies from metadata.frameworks
    # In order to hook them, we can check if a module imports something containing a framework name
    # e.g., if module imports 'fastapi', add dependency from module to 'FastAPI'
    for framework in metadata.frameworks:
        # Add dependency to adjacency list
        # If not present, initialize it
        if framework not in adjacency_list:
            adjacency_list[framework] = []
            
        for mod in analysis.modules:
            for imp in mod.imports:
                if framework.lower() in imp.lower():
                    if framework not in adjacency_list[mod.name]:
                        adjacency_list[mod.name].append(framework)

    # Clean up duplicate and self dependencies
    for k in adjacency_list:
        adjacency_list[k] = sorted(list(set([dep for dep in adjacency_list[k] if dep != k])))

    # 3. Generate Mermaid Representation
    mermaid_lines = ["graph TD"]
    # Add nodes/edges
    # Let's add nodes first to ensure labels are nice
    for node in sorted(adjacency_list.keys()):
        # Escape brackets
        node_escaped = node.replace("[", "").replace("]", "")
        mermaid_lines.append(f'    {node_escaped}["{node}"]')
        
    for node, deps in sorted(adjacency_list.items()):
        node_escaped = node.replace("[", "").replace("]", "")
        for dep in sorted(deps):
            dep_escaped = dep.replace("[", "").replace("]", "")
            mermaid_lines.append(f"    {node_escaped} --> {dep_escaped}")
            
    mermaid_str = "\n".join(mermaid_lines)

    # 4. Generate Graphviz DOT Representation
    dot_lines = ["digraph G {", '    node [shape=box];']
    for node, deps in sorted(adjacency_list.items()):
        for dep in sorted(deps):
            dot_lines.append(f'    "{node}" -> "{dep}";')
    dot_lines.append("}")
    dot_str = "\n".join(dot_lines)

    return DependencyGraph(
        adjacency_list=adjacency_list,
        mermaid=mermaid_str,
        graphviz=dot_str
    )

from pathlib import Path
from typing import Dict, List, Any, Optional
from backend.models.schemas import (
    RepositoryMetadata, StaticAnalysis, KnowledgeGraph, GraphNode, GraphEdge
)

def build_knowledge_graph(metadata: RepositoryMetadata, analysis: StaticAnalysis) -> KnowledgeGraph:
    """
    Constructs a semantic Knowledge Graph representing the repository,
    including files, classes, functions, api routes, database models, and dependencies.
    """
    nodes = []
    edges = []
    
    # 1. Add Repository Node
    repo_id = f"repo:{metadata.repo_name}"
    nodes.append(GraphNode(
        id=repo_id,
        label=metadata.repo_name,
        type="Repository",
        properties={
            "branch": metadata.git_branch or "",
            "commit": metadata.git_commit or "",
            "build_system": metadata.build_system or "",
            "package_manager": metadata.package_manager or ""
        }
    ))

    # 2. Add Directory and File nodes from directory tree recursively
    def add_tree_nodes(node_dict: Dict[str, Any], parent_id: str):
        name = node_dict["name"]
        path = node_dict["path"]
        node_type = node_dict["type"]
        
        if node_type == "directory":
            dir_id = f"dir:{path}"
            nodes.append(GraphNode(
                id=dir_id,
                label=name,
                type="Directory",
                properties={"path": path}
            ))
            # Edge from parent to directory
            edges.append(GraphEdge(
                source=parent_id,
                target=dir_id,
                type="contains"
            ))
            # Recurse children
            for child in node_dict.get("children", []):
                add_tree_nodes(child, dir_id)
        else:
            file_id = f"file:{path}"
            nodes.append(GraphNode(
                id=file_id,
                label=name,
                type="File",
                properties={"path": path, "size": node_dict.get("size", 0)}
            ))
            # Edge from parent to file
            edges.append(GraphEdge(
                source=parent_id,
                target=file_id,
                type="contains"
            ))

    # Traverse children of root tree
    # Root node in tree is '.'
    root_children = metadata.directory_tree.get("children", [])
    for child in root_children:
        add_tree_nodes(child, repo_id)

    # 3. Add Module Nodes & Imports relationships
    # Modules map to files
    for mod in analysis.modules:
        mod_id = f"module:{mod.file_path}"
        nodes.append(GraphNode(
            id=mod_id,
            label=mod.name,
            type="Module",
            properties={"file_path": mod.file_path}
        ))
        
        # Link File to Module
        file_id = f"file:{mod.file_path}"
        edges.append(GraphEdge(
            source=file_id,
            target=mod_id,
            type="contains"
        ))

        # Module imports module
        # Note: mod.relationships has format imports:other_module_name
        for rel in mod.relationships:
            if rel.startswith("imports:"):
                target_name = rel.split("imports:")[1]
                # Find target module file path
                for other_mod in analysis.modules:
                    if other_mod.name == target_name:
                        edges.append(GraphEdge(
                            source=mod_id,
                            target=f"module:{other_mod.file_path}",
                            type="imports"
                        ))
                        break

    # 4. Add Class Nodes & Inherits relationships
    class_names_to_ids = {}
    for cls in analysis.classes:
        cls_id = f"class:{cls.file_path}:{cls.name}"
        class_names_to_ids[cls.name] = cls_id
        
        nodes.append(GraphNode(
            id=cls_id,
            label=cls.name,
            type="Class",
            properties={"file_path": cls.file_path, "methods": cls.methods}
        ))
        
        # Link Module/File to Class
        mod_id = f"module:{cls.file_path}"
        edges.append(GraphEdge(
            source=mod_id,
            target=cls_id,
            type="contains"
        ))

    # Add inheritance edges
    for cls in analysis.classes:
        cls_id = f"class:{cls.file_path}:{cls.name}"
        for parent in cls.parent_classes:
            if parent in class_names_to_ids:
                edges.append(GraphEdge(
                    source=cls_id,
                    target=class_names_to_ids[parent],
                    type="inherits"
                ))

    # 5. Add Function Nodes
    # Note: methods might be in functions list too.
    for func in analysis.functions:
        func_id = f"func:{func.file_path}:{func.name}"
        nodes.append(GraphNode(
            id=func_id,
            label=func.name,
            type="Function",
            properties={
                "file_path": func.file_path,
                "signature": func.signature,
                "visibility": func.visibility,
                "docstring": func.docstring or ""
            }
        ))
        
        # Link Module or Class to Function
        # Check if function is a method of a class in the same file
        found_class = False
        for cls in analysis.classes:
            if cls.file_path == func.file_path and func.name in cls.methods:
                cls_id = f"class:{cls.file_path}:{cls.name}"
                edges.append(GraphEdge(
                    source=cls_id,
                    target=func_id,
                    type="contains"
                ))
                found_class = True
                break
                
        if not found_class:
            mod_id = f"module:{func.file_path}"
            edges.append(GraphEdge(
                source=mod_id,
                target=func_id,
                type="contains"
            ))

    # 6. Add API Route Nodes
    for idx, route in enumerate(analysis.api_routes):
        route_id = f"api:{route.http_method}:{route.route}"
        # Make sure route_id is unique
        nodes.append(GraphNode(
            id=route_id,
            label=f"{route.http_method} {route.route}",
            type="ApiRoute",
            properties={
                "route": route.route,
                "http_method": route.http_method,
                "handler": route.handler,
                "file_path": route.file_path
            }
        ))
        
        # Link API Route to its Handler function if it exists
        handler_func_id = f"func:{route.file_path}:{route.handler}"
        # Let's verify if that function node exists
        func_exists = any(n.id == handler_func_id for n in nodes)
        if func_exists:
            edges.append(GraphEdge(
                source=route_id,
                target=handler_func_id,
                type="exposes"
            ))
        else:
            # link to module
            mod_id = f"module:{route.file_path}"
            edges.append(GraphEdge(
                source=mod_id,
                target=route_id,
                type="exposes"
            ))

    # 7. Add Database Model Nodes & Relationships
    db_model_names_to_ids = {}
    for db_model in analysis.database.models:
        db_id = f"db:{db_model.model_name}"
        db_model_names_to_ids[db_model.model_name] = db_id
        
        nodes.append(GraphNode(
            id=db_id,
            label=db_model.model_name,
            type="DatabaseModel",
            properties={
                "fields": [f.model_dump() for f in db_model.fields]
            }
        ))
        
        # Link Repository or Module containing database config to DB Model
        # Let's search if there's a class with the same name representing this model
        linked_class_id = None
        for cls in analysis.classes:
            if cls.name == db_model.model_name:
                linked_class_id = f"class:{cls.file_path}:{cls.name}"
                edges.append(GraphEdge(
                    source=linked_class_id,
                    target=db_id,
                    type="references"
                ))
                break
        
        if not linked_class_id:
            edges.append(GraphEdge(
                source=repo_id,
                target=db_id,
                type="contains"
            ))

    # Add relations between database models
    for db_model in analysis.database.models:
        db_id = f"db:{db_model.model_name}"
        for rel in db_model.relationships:
            if rel.target_model in db_model_names_to_ids:
                edges.append(GraphEdge(
                    source=db_id,
                    target=db_model_names_to_ids[rel.target_model],
                    type="references",
                    properties={"relationship_type": rel.type}
                ))

    # 8. Add Configuration Nodes
    config = analysis.configuration
    if config.environment_variables:
        env_node_id = "config:env_vars"
        nodes.append(GraphNode(
            id=env_node_id,
            label="Environment Variables",
            type="Configuration",
            properties={"vars": config.environment_variables}
        ))
        edges.append(GraphEdge(source=repo_id, target=env_node_id, type="contains"))
        
    if config.docker:
        docker_node_id = "config:docker"
        nodes.append(GraphNode(
            id=docker_node_id,
            label="Docker Config",
            type="Configuration",
            properties=config.docker
        ))
        edges.append(GraphEdge(source=repo_id, target=docker_node_id, type="contains"))
        
    if config.makefiles:
        makefile_node_id = "config:makefiles"
        nodes.append(GraphNode(
            id=makefile_node_id,
            label="Makefile Targets",
            type="Configuration",
            properties={"targets": config.makefiles}
        ))
        edges.append(GraphEdge(source=repo_id, target=makefile_node_id, type="contains"))

    # 9. Add Dependency Nodes
    for framework in metadata.frameworks:
        dep_id = f"dep:{framework}"
        nodes.append(GraphNode(
            id=dep_id,
            label=framework,
            type="Dependency",
            properties={"type": "framework"}
        ))
        edges.append(GraphEdge(
            source=repo_id,
            target=dep_id,
            type="depends_on"
        ))

    return KnowledgeGraph(nodes=nodes, edges=edges)

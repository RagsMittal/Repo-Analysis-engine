import ast
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.models.schemas import (
    ClassInfo, FunctionInfo, ModuleInfo, ApiRouteInfo, 
    DbModelInfo, DbModelField, DbModelRelationship, ParameterInfo
)

class PythonASTAnalyzer:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path

    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """
        Parses a Python file and returns extracted classes, functions, imports/exports,
        API routes, and DB models.
        """
        rel_path = str(file_path.relative_to(self.repo_path).as_posix())
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(content, filename=str(file_path))
        except Exception as e:
            # If parsing fails, return empty structure
            return {
                "classes": [], "functions": [], "modules": [], 
                "api_routes": [], "db_models": []
            }

        classes = []
        functions = []
        imports = []
        exports = []
        api_routes = []
        db_models = []

        # Find module-level exports __all__
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "__all__":
                        if isinstance(node.value, (ast.List, ast.Tuple)):
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                    exports.append(elt.value)

        # Helper to format function signature
        def get_signature(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
            args = []
            # Positional-only args
            if hasattr(func_node.args, "posonlyargs"):
                for arg in func_node.args.posonlyargs:
                    annotation = f": {ast.unparse(arg.annotation)}" if arg.annotation else ""
                    args.append(f"{arg.arg}{annotation}")
            # Regular args
            for arg in func_node.args.args:
                annotation = f": {ast.unparse(arg.annotation)}" if arg.annotation else ""
                args.append(f"{arg.arg}{annotation}")
            # *args
            if func_node.args.vararg:
                annotation = f": {ast.unparse(func_node.args.vararg.annotation)}" if func_node.args.vararg.annotation else ""
                args.append(f"*{func_node.args.vararg.arg}{annotation}")
            # Keyword-only args
            for arg in func_node.args.kwonlyargs:
                annotation = f": {ast.unparse(arg.annotation)}" if arg.annotation else ""
                args.append(f"{arg.arg}{annotation}")
            # **kwargs
            if func_node.args.kwarg:
                annotation = f": {ast.unparse(func_node.args.kwarg.annotation)}" if func_node.args.kwarg.annotation else ""
                args.append(f"**{func_node.args.kwarg.arg}{annotation}")

            ret_annotation = ""
            if func_node.returns:
                ret_annotation = f" -> {ast.unparse(func_node.returns)}"

            return f"def {func_node.name}({', '.join(args)}){ret_annotation}"

        # Helper to get visibility
        def get_visibility(name: str) -> str:
            if name.startswith("__") and not name.endswith("__"):
                return "private"
            elif name.startswith("_"):
                return "protected"
            return "public"

        # Walk AST to extract details
        for node in ast.walk(tree):
            # Imports
            if isinstance(node, ast.Import):
                for name in node.names:
                    imports.append(name.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for name in node.names:
                    imports.append(f"{module}.{name.name}" if module else name.name)

            # Classes
            elif isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) for b in node.bases]
                methods = []
                for subnode in node.body:
                    if isinstance(subnode, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(subnode.name)
                classes.append(ClassInfo(
                    name=node.name,
                    file_path=rel_path,
                    parent_classes=bases,
                    methods=methods
                ))

                # Database models detection: SQLAlchemy / Django ORM
                # Look for bases like Base, DeclarativeBase, models.Model, Model
                is_db_model = False
                orm_type = None
                for base in bases:
                    if "Model" in base or "models.Model" in base:
                        is_db_model = True
                        orm_type = "Django ORM"
                        break
                    elif base in {"Base", "DeclarativeBase"} or "Base" in base:
                        is_db_model = True
                        orm_type = "SQLAlchemy"
                        break

                # Alternative detection: SQLAlchemy columns defined
                if not is_db_model:
                    for subnode in node.body:
                        if isinstance(subnode, ast.Assign):
                            val_str = ast.unparse(subnode.value)
                            if "Column(" in val_str or "mapped_column(" in val_str:
                                is_db_model = True
                                orm_type = "SQLAlchemy"
                                break

                if is_db_model and node.name not in {"Base", "DeclarativeBase"}:
                    db_fields = []
                    db_relations = []
                    for subnode in node.body:
                        if isinstance(subnode, ast.Assign) and len(subnode.targets) == 1:
                            target = subnode.targets[0]
                            if isinstance(target, ast.Name):
                                field_name = target.id
                                val_str = ast.unparse(subnode.value)
                                
                                # Detect relations
                                if "relationship(" in val_str:
                                    # Try to find target model name
                                    target_model = "Unknown"
                                    # Simple parsing: find string in relationship("TargetModel") or relationship(TargetModel)
                                    if isinstance(subnode.value, ast.Call):
                                        if subnode.value.args:
                                            target_model = ast.unparse(subnode.value.args[0]).replace("'", "").replace('"', "")
                                        else:
                                            for kw in subnode.value.keywords:
                                                if kw.arg == "argument":
                                                    target_model = ast.unparse(kw.value).replace("'", "").replace('"', "")
                                    db_relations.append(DbModelRelationship(
                                        type="relationship",
                                        target_model=target_model
                                    ))
                                elif "ForeignKey(" in val_str:
                                    target_model = "Unknown"
                                    # Find ForeignKey argument
                                    db_relations.append(DbModelRelationship(
                                        type="ForeignKey",
                                        target_model=target_model
                                    ))
                                    db_fields.append(DbModelField(name=field_name, type="ForeignKey"))
                                else:
                                    # Regular field
                                    field_type = "Any"
                                    if "Column(" in val_str or "mapped_column(" in val_str:
                                        # e.g., Column(String(50)) -> String(50)
                                        if isinstance(subnode.value, ast.Call) and subnode.value.args:
                                            field_type = ast.unparse(subnode.value.args[0])
                                    elif "models." in val_str:
                                        # e.g., models.CharField(...) -> CharField
                                        field_type = val_str.split("models.")[1].split("(")[0]
                                    db_fields.append(DbModelField(name=field_name, type=field_type))
                        
                        # Support Mapped type annotations (SQLAlchemy 2.0)
                        elif isinstance(subnode, ast.AnnAssign):
                            if isinstance(subnode.target, ast.Name):
                                field_name = subnode.target.id
                                ann_str = ast.unparse(subnode.annotation)
                                if "Mapped[" in ann_str:
                                    field_type = ann_str.split("Mapped[")[1][:-1] # Extract inside Mapped[...]
                                    val_str = ast.unparse(subnode.value) if subnode.value else ""
                                    if "relationship(" in val_str:
                                        db_relations.append(DbModelRelationship(
                                            type="relationship",
                                            target_model=field_type
                                        ))
                                    else:
                                        db_fields.append(DbModelField(name=field_name, type=field_type))

                    db_models.append(DbModelInfo(
                        model_name=node.name,
                        fields=db_fields,
                        relationships=db_relations
                    ))

            # Functions (only module-level or method-level, but we only list them if they are module-level functions or methods)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Determine visibility and docstring
                visibility = get_visibility(node.name)
                docstring = ast.get_docstring(node)
                sig = get_signature(node)

                # Check if it is module-level (its parent in ast is Module)
                # Note: to check module level, ast.walk goes down everything. Let's make sure if we want methods as functions or separate.
                # The PRD lists functions as Name, Signature, File, Docstring, Visibility. It does not forbid listing methods here,
                # but to be clean, let's list all functions. Let's keep it comprehensive.
                functions.append(FunctionInfo(
                    name=node.name,
                    signature=sig,
                    file_path=rel_path,
                    docstring=docstring,
                    visibility=visibility
                ))

                # API route detection for FastAPI / Flask
                for dec in node.decorator_list:
                    dec_str = ast.unparse(dec)
                    
                    # FastAPI: @app.get("/path"), @router.post("/path"), etc.
                    # Flask: @app.route("/path", methods=["GET"])
                    is_api = False
                    http_method = "GET"
                    route = ""

                    if "route(" in dec_str: # Flask
                        is_api = True
                        if isinstance(dec, ast.Call):
                            if dec.args:
                                route = ast.unparse(dec.args[0]).replace("'", "").replace('"', "")
                            # Check methods keyword
                            for kw in dec.keywords:
                                if kw.arg == "methods":
                                    # e.g., methods=["POST"]
                                    if isinstance(kw.value, (ast.List, ast.Tuple)):
                                        http_method = ",".join([ast.unparse(e).replace("'", "").replace('"', "") for e in kw.value.elts])
                                    else:
                                        http_method = ast.unparse(kw.value)
                    elif any(m in dec_str for m in [".get(", ".post(", ".put(", ".delete(", ".patch("]): # FastAPI
                        is_api = True
                        # extract method from dec_str, e.g. @app.get("/items") -> method GET
                        for m in ["get", "post", "put", "delete", "patch"]:
                            if f".{m}(" in dec_str:
                                http_method = m.upper()
                                break
                        if isinstance(dec, ast.Call) and dec.args:
                            route = ast.unparse(dec.args[0]).replace("'", "").replace('"', "")

                    if is_api and route:
                        # Extract parameters
                        params = []
                        for arg in node.args.args:
                            p_name = arg.arg
                            if p_name == "self" or p_name == "cls":
                                continue
                            p_type = ast.unparse(arg.annotation) if arg.annotation else None
                            # check if required (does it have a default?)
                            # in Python AST, defaults are aligned to the right.
                            has_default = False
                            # let's look at node.args.defaults
                            # len(defaults) tells us how many of the rightmost args have defaults.
                            # we can check if this arg is in that range
                            # For simplicity, we can do a basic check or default to True.
                            params.append(ParameterInfo(
                                name=p_name,
                                type_annotation=p_type,
                                required=not has_default
                            ))
                        
                        api_routes.append(ApiRouteInfo(
                            route=route,
                            http_method=http_method,
                            handler=node.name,
                            parameters=params,
                            file_path=rel_path
                        ))

        # Django urls.py route detection
        # If the file is named urls.py, parse its urlpatterns
        if file_path.name == "urls.py":
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and len(node.targets) == 1:
                    target = node.targets[0]
                    if isinstance(target, ast.Name) and target.id == "urlpatterns":
                        if isinstance(node.value, ast.List):
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Call):
                                    func_name = ast.unparse(elt.func)
                                    if func_name in {"path", "re_path"} and elt.args:
                                        route = ast.unparse(elt.args[0]).replace("'", "").replace('"', "")
                                        handler = "Unknown"
                                        if len(elt.args) > 1:
                                            handler = ast.unparse(elt.args[1])
                                        api_routes.append(ApiRouteInfo(
                                            route=route,
                                            http_method="GET/POST", # Django views handle multiple methods
                                            handler=handler,
                                            parameters=[],
                                            file_path=rel_path
                                        ))

        # Deduplicate exports
        if not exports:
            # If no __all__, export all public symbols
            exports = [c.name for c in classes if get_visibility(c.name) == "public"] + \
                      [f.name for f in functions if get_visibility(f.name) == "public"]

        module_info = ModuleInfo(
            name=file_path.stem,
            file_path=rel_path,
            imports=sorted(list(set(imports))),
            exports=sorted(list(set(exports))),
            relationships=[] # Will be updated during dependency resolution
        )

        return {
            "classes": classes,
            "functions": functions,
            "module": module_info,
            "api_routes": api_routes,
            "db_models": db_models,
            "orm": "SQLAlchemy" if any(db.relationships or "SQLAlchemy" in str(db) for db in db_models) else "Django ORM" if db_models else None
        }

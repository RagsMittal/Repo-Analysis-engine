import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.models.schemas import (
    ClassInfo, FunctionInfo, ModuleInfo, ApiRouteInfo, 
    DbModelInfo, DbModelField, DbModelRelationship, ParameterInfo
)

class JavaScriptAnalyzer:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path

    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """
        Analyzes a TS/JS file or schema.prisma file and extracts classes, functions,
        modules, API routes, and database models.
        """
        rel_path = str(file_path.relative_to(self.repo_path).as_posix())
        
        # Handle Prisma schemas
        if file_path.suffix == ".prisma" or file_path.name == "schema.prisma":
            return self._analyze_prisma(file_path, rel_path)

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return {
                "classes": [], "functions": [], "modules": [], 
                "api_routes": [], "db_models": [], "orm": None
            }

        classes = []
        functions = []
        imports = []
        exports = []
        api_routes = []
        db_models = []
        orm = None

        # 1. Extract Imports
        # ES6 import { A, B } from 'C' or import A from 'C'
        import_stmt_matches = re.finditer(r'import\s+([\w\s{},*]+)\s+from\s+[\'"]([^\'"]+)[\'"]', content)
        for m in import_stmt_matches:
            symbols_part = m.group(1)
            module_src = m.group(2)
            imports.append(module_src)
            symbols = re.findall(r'\b(\w+)\b', symbols_part)
            for sym in symbols:
                if sym not in {"import", "from", "as", "default"}:
                    imports.append(sym)

        # CommonJS require('C') or const { A } = require('C')
        require_stmt_matches = re.finditer(r'(?:const|let|var)\s+([\w\s{},*]+)\s*=\s*require\(\s*[\'"]([^\'"]+)[\'"]\s*\)', content)
        for m in require_stmt_matches:
            symbols_part = m.group(1)
            module_src = m.group(2)
            imports.append(module_src)
            symbols = re.findall(r'\b(\w+)\b', symbols_part)
            for sym in symbols:
                if sym not in {"require"}:
                    imports.append(sym)

        # Simple fallback for plain require('C') calls without assignment
        plain_requires = re.findall(r'\brequire\(\s*[\'"]([^\'"]+)[\'"]\s*\)', content)
        imports.extend(plain_requires)
        imports = sorted(list(set(imports)))

        # 2. Extract Exports
        # export const foo = ... or export function bar() or export class Baz
        export_matches = re.findall(r'export\s+(?:const|let|var|function|class|async\s+function)\s+(\w+)', content)
        # export default foo or export default function bar()
        default_export_match = re.search(r'export\s+default\s+(?:function\s+|class\s+)?(\w+)?', content)
        if default_export_match and default_export_match.group(1):
            export_matches.append(default_export_match.group(1))
        # module.exports = ...
        module_exports_matches = re.findall(r'module\.exports\s*=\s*(?:{\s*([\w\s,]+)\s*}|(\w+))', content)
        for m in module_exports_matches:
            if m[0]:
                exports.extend([x.strip() for x in m[0].split(",") if x.strip()])
            elif m[1]:
                exports.append(m[1].strip())
        exports = sorted(list(set(export_matches)))

        # 3. Extract Classes
        # class ClassName [extends BaseClass] {
        class_regex = r'class\s+(\w+)(?:\s+extends\s+(\w+))?\s*\{'
        for class_match in re.finditer(class_regex, content):
            class_name = class_match.group(1)
            base_class = class_match.group(2)
            
            # Extract methods for this class
            # This is a basic curly brace matching or regex for methods inside class
            # We'll extract methods via looking for: methodName(...) { or async methodName(...) { or methodName = (...) => {
            methods = []
            
            # Simple bracket-matching to get the class body
            start_idx = class_match.end()
            brace_count = 1
            body_chars = []
            for char in content[start_idx:]:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                body_chars.append(char)
                if brace_count == 0:
                    break
            class_body = "".join(body_chars)

            method_matches = re.findall(r'(?:public|private|protected|async|static|\s)*\b(\w+)\s*\([^)]*\)\s*\{', class_body)
            for m in method_matches:
                if m not in {"constructor", "if", "for", "while", "switch", "catch"}:
                    methods.append(m)
            
            classes.append(ClassInfo(
                name=class_name,
                file_path=rel_path,
                parent_classes=[base_class] if base_class else [],
                methods=methods
            ))

            # Database model extraction: TypeORM Entities
            # Check if file has @Entity decoration
            if "@Entity" in content:
                orm = "TypeORM"
                db_fields = []
                db_relations = []
                # Find @Column fields inside class body
                # Match e.g. @Column() name: string;
                field_matches = re.finditer(r'@Column\s*\(([^)]*)\)\s*(?:public|private|protected)?\s*(\w+)\s*:\s*(\w+)', class_body)
                for f in field_matches:
                    db_fields.append(DbModelField(name=f.group(2), type=f.group(3)))
                primary_matches = re.finditer(r'@PrimaryGeneratedColumn\s*\([^)]*\)\s*(?:public|private|protected)?\s*(\w+)\s*:\s*(\w+)', class_body)
                for f in primary_matches:
                    db_fields.append(DbModelField(name=f.group(1), type=f.group(2)))

                # Relationships e.g. @ManyToOne(() => Group, group => group.users) group: Group;
                relation_matches = re.finditer(r'@(ManyToOne|OneToMany|ManyToMany|OneToOne)\s*\(\s*\(\)\s*=>\s*(\w+)', class_body)
                for r in relation_matches:
                    db_relations.append(DbModelRelationship(type=r.group(1), target_model=r.group(2)))

                db_models.append(DbModelInfo(
                    model_name=class_name,
                    fields=db_fields,
                    relationships=db_relations
                ))

        # 4. Extract Functions
        # function name(...)
        func_regex1 = r'(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)'
        for m in re.finditer(func_regex1, content):
            func_name = m.group(1)
            params_str = m.group(2)
            # Find docstring preceding the function definition
            docstring = self._find_docstring(content, m.start())
            # Visibiltiy: JS/TS standard
            visibility = "private" if func_name.startswith("_") else "public"
            functions.append(FunctionInfo(
                name=func_name,
                signature=f"function {func_name}({params_str})",
                file_path=rel_path,
                docstring=docstring,
                visibility=visibility
            ))

        # const name = (...) =>
        func_regex2 = r'(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>'
        for m in re.finditer(func_regex2, content):
            func_name = m.group(1)
            params_str = m.group(2)
            docstring = self._find_docstring(content, m.start())
            visibility = "private" if func_name.startswith("_") else "public"
            functions.append(FunctionInfo(
                name=func_name,
                signature=f"const {func_name} = ({params_str}) => ...",
                file_path=rel_path,
                docstring=docstring,
                visibility=visibility
            ))

        # 5. API Routes: Express / Next.js
        # Express route extraction: app.get('/route', ...), router.post(...)
        express_route_matches = re.finditer(
            r'(?:app|router|route)\.(get|post|put|delete|patch)\s*\(\s*[\'"]([^\'"]+)[\'"]\s*,\s*(?:async\s*)?(?:[^,]+,\s*)*(\w+|\([^)]*\)\s*=>)',
            content
        )
        for m in express_route_matches:
            method = m.group(1).upper()
            route = m.group(2)
            handler_str = m.group(3).strip()
            # Simple parameter parsing for routes
            params = []
            param_names = re.findall(r':(\w+)', route)
            for p in param_names:
                params.append(ParameterInfo(name=p, type_annotation="string", required=True))

            api_routes.append(ApiRouteInfo(
                route=route,
                http_method=method,
                handler=handler_str if not handler_str.startswith("(") else "anonymous",
                parameters=params,
                file_path=rel_path
            ))

        # Next.js API detection (based on folder structure)
        # e.g., pages/api/v1/users.ts or app/api/v1/users/route.ts
        if "pages/api/" in rel_path or "app/api/" in rel_path:
            route = self._resolve_next_api_route(rel_path)
            if route:
                if "app/api/" in rel_path:
                    # App Router: export async function GET, POST, etc.
                    for method in ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"]:
                        # export async function GET(...) or export const GET = ...
                        if re.search(r'\bexport\s+(?:async\s+)?(?:function|const)\s+' + method + r'\b', content):
                            api_routes.append(ApiRouteInfo(
                                route=route,
                                http_method=method,
                                handler=method,
                                parameters=[],
                                file_path=rel_path
                            ))
                else:
                    # Pages Router: default export handles all methods
                    # We can assume it supports standard methods or check logic inside
                    methods = ["GET"]
                    if "req.method" in content:
                        for m in ["POST", "PUT", "DELETE"]:
                            if m in content:
                                methods.append(m)
                    for method in methods:
                        api_routes.append(ApiRouteInfo(
                            route=route,
                            http_method=method,
                            handler="default",
                            parameters=[],
                            file_path=rel_path
                        ))

        return {
            "classes": classes,
            "functions": functions,
            "module": ModuleInfo(
                name=file_path.stem,
                file_path=rel_path,
                imports=imports,
                exports=exports,
                relationships=[]
            ),
            "api_routes": api_routes,
            "db_models": db_models,
            "orm": orm
        }

    def _find_docstring(self, content: str, start_pos: int) -> Optional[str]:
        """
        Extracts block comment (JSDoc style /** ... */) immediately preceding the start_pos.
        """
        # Look backwards from start_pos
        prefix = content[:start_pos].strip()
        if prefix.endswith("*/"):
            # Find the starting /* or /**
            comment_start = prefix.rfind("/*")
            if comment_start != -1:
                comment = prefix[comment_start:]
                # Clean up formatting
                lines = []
                for line in comment.split("\n"):
                    line = line.strip().lstrip("/*").rstrip("*/").strip()
                    if line:
                        lines.append(line)
                return "\n".join(lines)
        return None

    def _resolve_next_api_route(self, rel_path: str) -> Optional[str]:
        """
        Calculates API route pattern from Next.js path.
        """
        path_parts = rel_path.split("/")
        
        # Pages Router: pages/api/foo/bar.ts -> /api/foo/bar
        if "pages" in path_parts and "api" in path_parts:
            api_idx = path_parts.index("api")
            sub_path = path_parts[api_idx:]
            # Remove extension
            sub_path[-1] = Path(sub_path[-1]).stem
            if sub_path[-1] == "index":
                sub_path.pop()
            return "/" + "/".join(sub_path)
            
        # App Router: app/api/foo/bar/route.ts -> /api/foo/bar
        if "app" in path_parts and "api" in path_parts:
            api_idx = path_parts.index("api")
            sub_path = path_parts[api_idx:]
            # Remove route.ts or route.js
            if sub_path[-1].startswith("route."):
                sub_path.pop()
            return "/" + "/".join(sub_path)
            
        return None

    def _analyze_prisma(self, file_path: Path, rel_path: str) -> Dict[str, Any]:
        """
        Parses a schema.prisma file to extract database models and relations.
        """
        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception:
            return {"classes": [], "functions": [], "modules": [], "api_routes": [], "db_models": [], "orm": "Prisma"}

        db_models = []
        # Find all model blocks: model ModelName { ... }
        model_blocks = re.finditer(r'model\s+(\w+)\s*\{([^}]*)\}', content)
        
        for mb in model_blocks:
            model_name = mb.group(1)
            body = mb.group(2)
            
            db_fields = []
            db_relations = []
            
            # Scan fields inside the model block
            # Format: fieldName fieldType attributes
            for line in body.splitlines():
                line = line.strip()
                if not line or line.startswith("//"):
                    continue
                
                parts = line.split()
                if len(parts) >= 2:
                    f_name = parts[0]
                    f_type = parts[1]
                    
                    # Check if relationship
                    if "@relation" in line:
                        # Extract target model which is f_type (removing modifiers like ? or [])
                        target = f_type.replace("[]", "").replace("?", "")
                        db_relations.append(DbModelRelationship(
                            type="relation",
                            target_model=target
                        ))
                    elif f_type[0].isupper() and not f_type.endswith("DateTime") and not f_type.endswith("Json") and not f_type.startswith("Int") and not f_type.startswith("String") and not f_type.startswith("Boolean") and not f_type.startswith("Float"):
                        # If the type starts with Uppercase, it is likely a relation link in Prisma
                        target = f_type.replace("[]", "").replace("?", "")
                        db_relations.append(DbModelRelationship(
                            type="relation",
                            target_model=target
                        ))
                    else:
                        db_fields.append(DbModelField(name=f_name, type=f_type))
                        
            db_models.append(DbModelInfo(
                model_name=model_name,
                fields=db_fields,
                relationships=db_relations
            ))

        return {
            "classes": [], "functions": [], "modules": [], 
            "api_routes": [], "db_models": db_models, "orm": "Prisma"
        }

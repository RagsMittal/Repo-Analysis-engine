import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.models.schemas import (
    ClassInfo, FunctionInfo, ModuleInfo, ApiRouteInfo, 
    DbModelInfo, DbModelField, DbModelRelationship, ParameterInfo
)

class JavaAnalyzer:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path

    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """
        Analyzes a Java file, extracting classes, methods (functions), imports,
        and Spring Boot endpoints.
        """
        rel_path = str(file_path.relative_to(self.repo_path).as_posix())
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return {
                "classes": [], "functions": [], "modules": [], 
                "api_routes": [], "db_models": []
            }

        classes = []
        functions = []
        imports = []
        api_routes = []
        db_models = []

        # 1. Imports
        import_matches = re.findall(r'import\s+([\w.]+)\s*;', content)
        imports = sorted(list(set(import_matches)))

        # 2. Package definition
        package_match = re.search(r'package\s+([\w.]+)\s*;', content)
        package_name = package_match.group(1) if package_match else ""

        # 3. Class definitions
        # public class MyClass extends BaseClass implements Interface
        class_regex = r'(?:public|private|protected|abstract|static|\s)*class\s+(\w+)(?:\s+extends\s+(\w+))?(?:\s+implements\s+([\w\s,]+))?\s*\{'
        
        # Check class level mapping for Spring Boot
        # @RequestMapping("/api") or @RequestMapping(value = "/api")
        class_request_mapping = ""
        class_mapping_match = re.search(r'@RequestMapping\s*\(\s*(?:value\s*=\s*)?[\'"]([^\'"]+)[\'"]\s*\)', content)
        if class_mapping_match:
            class_request_mapping = class_mapping_match.group(1)

        for class_match in re.finditer(class_regex, content):
            class_name = class_match.group(1)
            extends_class = class_match.group(2)
            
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

            # Methods inside class
            # e.g., public ResponseEntity<User> getUser(@PathVariable Long id) {
            # Let's match typical method signatures: visibility returnType methodName(args) {
            method_regex = r'(public|protected|private)\s+([\w<>[\]]+)\s+(\w+)\s*\(([^)]*)\)\s*(?:throws\s+[\w\s,]+)?\s*\{'
            methods = []
            
            for m in re.finditer(method_regex, class_body):
                visibility = m.group(1)
                ret_type = m.group(2)
                method_name = m.group(3)
                args_str = m.group(4)
                
                if method_name not in {"if", "for", "while", "switch", "catch", "synchronized"}:
                    methods.append(method_name)
                    
                    # Create FunctionInfo
                    sig = f"{visibility} {ret_type} {method_name}({args_str})"
                    docstring = None # Java Javadoc parsing could be added if needed
                    
                    functions.append(FunctionInfo(
                        name=method_name,
                        signature=sig,
                        file_path=rel_path,
                        docstring=docstring,
                        visibility=visibility
                    ))

                    # Spring Boot Route Mapping detection on methods
                    # @GetMapping("/users"), @PostMapping(value = "/users"), etc.
                    mapping_regex = r'@(GetMapping|PostMapping|PutMapping|DeleteMapping|RequestMapping)\s*\(\s*(?:value\s*=\s*)?[\'"]([^\'"]+)[\'"]\s*\)'
                    # Search mapping decorator in the text preceding the method
                    # Let's find the method start index relative to class_body
                    method_start = m.start()
                    # Look at the previous 300 characters
                    pre_text = class_body[max(0, method_start - 300):method_start]
                    mapping_match = re.search(mapping_regex, pre_text)
                    if mapping_match:
                        mapping_type = mapping_match.group(1)
                        method_route = mapping_match.group(2)
                        
                        http_method = "GET"
                        if mapping_type == "PostMapping": http_method = "POST"
                        elif mapping_type == "PutMapping": http_method = "PUT"
                        elif mapping_type == "DeleteMapping": http_method = "DELETE"
                        elif mapping_type == "RequestMapping": http_method = "GET/POST" # fallback
                        
                        full_route = class_request_mapping + method_route
                        if not full_route.startswith("/"):
                            full_route = "/" + full_route

                        # Parameter extraction
                        # e.g., @PathVariable Long id, @RequestParam(name="foo") String foo
                        params = []
                        arg_parts = args_str.split(",")
                        for arg_part in arg_parts:
                            arg_part = arg_part.strip()
                            if not arg_part:
                                continue
                            # Find variable name and type
                            # last word is name, second last is type
                            subparts = arg_part.split()
                            if len(subparts) >= 2:
                                p_name = subparts[-1]
                                p_type = subparts[-2]
                                params.append(ParameterInfo(
                                    name=p_name,
                                    type_annotation=p_type,
                                    required=True # basic assumption
                                ))

                        api_routes.append(ApiRouteInfo(
                            route=full_route,
                            http_method=http_method,
                            handler=f"{class_name}.{method_name}",
                            parameters=params,
                            file_path=rel_path
                        ))

            classes.append(ClassInfo(
                name=class_name,
                file_path=rel_path,
                parent_classes=[extends_class] if extends_class else [],
                methods=methods
            ))

        # Exports in Java: all public classes and their public methods
        exports = [c.name for c in classes]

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
            "orm": None
        }

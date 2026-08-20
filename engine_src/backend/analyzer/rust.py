import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.models.schemas import (
    ClassInfo, FunctionInfo, ModuleInfo, ApiRouteInfo, 
    DbModelInfo, ParameterInfo
)

class RustAnalyzer:
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path

    def analyze_file(self, file_path: Path) -> Dict[str, Any]:
        """
        Analyzes a Rust file, extracting structs as classes, impl blocks as methods,
        functions, and imports.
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

        # 1. Imports: use path::to::module;
        import_matches = re.findall(r'\buse\s+([\w::{}*]+)\s*;', content)
        imports = sorted(list(set(import_matches)))

        # 2. Struct definitions (mapped as ClassInfo)
        # pub struct MyStruct { ... } or struct MyStruct;
        struct_regex = r'(?:pub(?:\([^)]*\))?\s+)?struct\s+(\w+)'
        struct_names = []
        for m in re.finditer(struct_regex, content):
            struct_name = m.group(1)
            struct_names.append(struct_name)

        # Map impl blocks to get methods for these structs
        # impl MyStruct { ... } or impl MyTrait for MyStruct { ... }
        impl_methods = {} # struct -> list of methods
        impl_regex = r'\bimpl\s+(?:[\w<>]+\s+for\s+)?(\w+)\b'
        for impl_match in re.finditer(impl_regex, content):
            struct_name = impl_match.group(1)
            if struct_name in struct_names:
                # Find body of impl
                start_idx = impl_match.end()
                brace_count = 0
                body_chars = []
                # Find first opening brace
                found_brace = False
                for char in content[start_idx:]:
                    if char == '{':
                        found_brace = True
                        brace_count += 1
                        continue
                    if found_brace:
                        if char == '{':
                            brace_count += 1
                        elif char == '}':
                            brace_count -= 1
                        if brace_count == 0:
                            break
                        body_chars.append(char)
                impl_body = "".join(body_chars)

                # Extract functions inside impl: pub fn my_func(...) or fn my_func(...)
                fn_matches = re.findall(r'(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)\s*\(', impl_body)
                for f in fn_matches:
                    if f not in impl_methods:
                        impl_methods[f] = []
                    # Keep track of which struct it belongs to
                    if struct_name not in impl_methods:
                        impl_methods[struct_name] = []
                    impl_methods[struct_name].append(f)

        for s_name in struct_names:
            classes.append(ClassInfo(
                name=s_name,
                file_path=rel_path,
                parent_classes=[],
                methods=impl_methods.get(s_name, [])
            ))

        # 3. Functions (both freestanding and within impl, but we extract freestanding ones or all)
        # pub fn my_func(...) or fn my_func(...)
        func_regex = r'(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)\s*\(([^)]*)\)(?:\s*->\s*([\w::\s<>()[\]&,*]+))?\s*\{'
        for m in re.finditer(func_regex, content):
            func_name = m.group(1)
            args_str = m.group(2)
            ret_type = m.group(3) or ""
            ret_str = f" -> {ret_type.strip()}" if ret_type else ""
            sig = f"fn {func_name}({args_str.strip()}){ret_str}"

            # Visibility
            # Check if match starts with pub
            visibility = "public" if m.group(0).strip().startswith("pub") else "private"

            # Check if this function has already been added as a method.
            # We can still add all functions or just freestanding ones. The PRD lists functions. Let's add it.
            # Docstrings: Rust uses /// or // for comments preceding the function.
            docstring = None
            pre_func_text = content[max(0, m.start() - 300):m.start()].strip()
            comment_lines = []
            for line in reversed(pre_func_text.splitlines()):
                line = line.strip()
                if line.startswith("///") or line.startswith("//"):
                    comment_lines.insert(0, line.lstrip("/").strip())
                elif line.startswith("#["): # decorator/attributes in Rust
                    continue
                else:
                    break
            if comment_lines:
                docstring = "\n".join(comment_lines)

            functions.append(FunctionInfo(
                name=func_name,
                signature=sig,
                file_path=rel_path,
                docstring=docstring,
                visibility=visibility
            ))

        # Exports in Rust: pub functions and structs
        exports = []
        for c in classes:
            exports.append(c.name)
        for f in functions:
            if f.visibility == "public":
                exports.append(f.name)

        return {
            "classes": classes,
            "functions": functions,
            "module": ModuleInfo(
                name=file_path.stem,
                file_path=rel_path,
                imports=imports,
                exports=sorted(list(set(exports))),
                relationships=[]
            ),
            "api_routes": api_routes,
            "db_models": db_models,
            "orm": None
        }

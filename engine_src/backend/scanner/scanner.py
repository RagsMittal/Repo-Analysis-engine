import os
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional
from backend.models.schemas import RepositoryMetadata

IGNORED_DIRS = {
    "node_modules", "dist", "build", "target", ".git", "__pycache__",
    "tests", "test", "benchmarks", "docs", "venv", ".venv", ".vscode", ".idea"
}

def get_git_info(repo_path: Path) -> tuple[Optional[str], Optional[str]]:
    """
    Extracts current branch name and commit hash.
    First tries directly reading the .git directory structure to be fast and independent of the git executable.
    Falls back to git CLI command execution if direct read fails.
    """
    git_dir = repo_path / ".git"
    branch = None
    commit = None

    if git_dir.exists() and git_dir.is_dir():
        try:
            head_file = git_dir / "HEAD"
            if head_file.exists():
                head_content = head_file.read_text(encoding="utf-8").strip()
                if head_content.startswith("ref:"):
                    ref_path = head_content.split("ref:")[1].strip()
                    branch = ref_path.split("/")[-1]
                    ref_file = git_dir / ref_path
                    if ref_file.exists():
                        commit = ref_file.read_text(encoding="utf-8").strip()
                    else:
                        # Check packed-refs if ref file does not exist individually
                        packed_refs = git_dir / "packed-refs"
                        if packed_refs.exists():
                            for line in packed_refs.read_text(encoding="utf-8").splitlines():
                                if line.startswith("#") or not line.strip():
                                    continue
                                parts = line.strip().split()
                                if len(parts) == 2 and parts[1] == ref_path:
                                    commit = parts[0]
                                    break
                else:
                    # Detached head
                    commit = head_content
                    branch = "HEAD"
        except Exception:
            pass

    # Fallback to Git CLI
    if not branch or not commit:
        try:
            # We must specify the Cwd as repo_path
            branch_proc = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                check=False
            )
            if branch_proc.returncode == 0:
                branch = branch_proc.stdout.strip()
            
            commit_proc = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                check=False
            )
            if commit_proc.returncode == 0:
                commit = commit_proc.stdout.strip()
        except Exception:
            pass

    return branch, commit

def build_directory_tree(current_path: Path, root_path: Path) -> Dict[str, Any]:
    """
    Recursively builds a tree representing the directory structure, ignoring specified directories.
    """
    rel_path = current_path.relative_to(root_path)
    name = current_path.name if current_path != root_path else "."
    
    if current_path.is_file():
        try:
            size = current_path.stat().st_size
        except Exception:
            size = 0
        return {
            "name": name,
            "path": str(rel_path.as_posix()),
            "type": "file",
            "size": size
        }
    
    # It is a directory
    children = []
    try:
        for entry in sorted(current_path.iterdir(), key=lambda e: (e.is_file(), e.name.lower())):
            if entry.name in IGNORED_DIRS:
                continue
            children.append(build_directory_tree(entry, root_path))
    except Exception:
        pass
        
    return {
        "name": name,
        "path": str(rel_path.as_posix()),
        "type": "directory",
        "children": children
    }

def scan_repository(repo_path: Path) -> RepositoryMetadata:
    """
    Scans repository and compiles metadata.
    """
    if not repo_path.exists() or not repo_path.is_dir():
        raise ValueError(f"Path does not exist or is not a directory: {repo_path}")

    repo_name = repo_path.resolve().name
    git_branch, git_commit = get_git_info(repo_path)

    # Extension mapping
    ext_map = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".ts": "TypeScript",
        ".tsx": "TypeScript",
        ".java": "Java",
        ".rs": "Rust",
        ".go": "Go",
        ".cpp": "C++",
        ".cc": "C++",
        ".cxx": "C++",
        ".h": "C++",
        ".hpp": "C++",
        ".c": "C",
        ".cs": "C#",
        ".rb": "Ruby",
        ".php": "PHP",
        ".swift": "Swift",
        ".kt": "Kotlin",
        ".html": "HTML",
        ".css": "CSS",
        ".sh": "Shell",
        ".bat": "Shell",
        ".ps1": "Shell",
        ".md": "Markdown",
        ".json": "Configuration",
        ".yaml": "Configuration",
        ".yml": "Configuration",
        ".toml": "Configuration",
        ".xml": "Configuration",
    }

    # Tracking stats
    lang_file_counts = {}
    total_files = 0
    total_dirs = 0
    total_loc = 0
    config_files = []
    frameworks = set()
    package_managers = set()
    build_systems = set()
    ci_cd = []
    dockerized = False

    # Standard configuration filenames we want to check for inclusion in metadata
    config_filenames = {
        "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
        "tsconfig.json", "pyproject.toml", "requirements.txt", "Pipfile", "Pipfile.lock",
        "poetry.lock", "Cargo.toml", "Cargo.lock", "pom.xml", "build.gradle",
        "Makefile", "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
        ".eslintrc", ".eslintrc.js", ".eslintrc.json", ".prettierrc", "ruff.toml",
        ".env", ".env.example", ".env.local", "setup.py", "schema.prisma"
    }

    # Traverse directory
    for root, dirs, files in os.walk(repo_path):
        # Exclude ignored dirs in-place
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        
        rel_root = Path(root).relative_to(repo_path)
        total_dirs += 1

        # Check CI/CD paths specifically
        # e.g., Github Actions in .github/workflows/
        if ".github" in rel_root.parts and "workflows" in rel_root.parts:
            for file in files:
                if file.endswith((".yml", ".yaml")):
                    ci_cd.append(f"GitHub Actions: {file}")
        if ".gitlab-ci.yml" in files:
            ci_cd.append("GitLab CI")

        for file in files:
            file_path = Path(root) / file
            rel_file_path = file_path.relative_to(repo_path)
            total_files += 1

            if file in config_filenames:
                config_files.append(str(rel_file_path.as_posix()))

            # Check for Docker
            if file == "Dockerfile":
                dockerized = True

            # Scan files for framework indicators
            # Read config files content to detect frameworks/package managers
            file_content = ""
            if file in {"package.json", "requirements.txt", "pyproject.toml", "Cargo.toml", "pom.xml", "build.gradle"}:
                try:
                    file_content = file_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass

            # JS/TS framework/dependency detection
            if file == "package.json" and file_content:
                if "next" in file_content: frameworks.add("Next.js")
                if "react" in file_content: frameworks.add("React")
                if "express" in file_content: frameworks.add("Express")
                if "prisma" in file_content: frameworks.add("Prisma")
                if "typeorm" in file_content: frameworks.add("TypeORM")
                # Package managers
                package_managers.add("npm") # Default for package.json
            if file == "package-lock.json":
                package_managers.add("npm")
            if file == "yarn.lock":
                package_managers.add("yarn")
            if file == "pnpm-lock.yaml":
                package_managers.add("pnpm")

            # Python framework/dependency detection
            if file == "requirements.txt" and file_content:
                if "fastapi" in file_content.lower(): frameworks.add("FastAPI")
                if "flask" in file_content.lower(): frameworks.add("Flask")
                if "django" in file_content.lower(): frameworks.add("Django")
                if "sqlalchemy" in file_content.lower(): frameworks.add("SQLAlchemy")
                package_managers.add("pip")
            if file == "pyproject.toml" and file_content:
                if "fastapi" in file_content.lower(): frameworks.add("FastAPI")
                if "flask" in file_content.lower(): frameworks.add("Flask")
                if "django" in file_content.lower(): frameworks.add("Django")
                if "sqlalchemy" in file_content.lower(): frameworks.add("SQLAlchemy")
                if "poetry" in file_content.lower():
                    package_managers.add("poetry")
                    build_systems.add("poetry")
            if file == "poetry.lock":
                package_managers.add("poetry")
            if file == "Pipfile":
                package_managers.add("pipenv")
            
            # Rust framework/dependency detection
            if file == "Cargo.toml" and file_content:
                package_managers.add("cargo")
                build_systems.add("cargo")
                if "axum" in file_content.lower(): frameworks.add("Axum")
                if "actix" in file_content.lower(): frameworks.add("Actix")
                if "tokio" in file_content.lower(): frameworks.add("Tokio")

            # Java framework/dependency detection
            if file == "pom.xml" and file_content:
                package_managers.add("maven")
                build_systems.add("maven")
                if "spring-boot" in file_content.lower(): frameworks.add("Spring Boot")
            if file == "build.gradle" and file_content:
                package_managers.add("gradle")
                build_systems.add("gradle")
                if "spring-boot" in file_content.lower(): frameworks.add("Spring Boot")

            # Extension & LOC checking
            ext = file_path.suffix.lower()
            lang = ext_map.get(ext)
            if lang:
                lang_file_counts[lang] = lang_file_counts.get(lang, 0) + 1
                # Read LOC for code files
                if ext in {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".rs", ".go", ".c", ".cpp", ".cs", ".h", ".hpp", ".rb", ".php", ".swift", ".kt", ".sh", ".bat", ".ps1", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".xml", ".md"}:
                    try:
                        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                            loc = sum(1 for _ in f)
                            total_loc += loc
                    except Exception:
                        pass

    # Clean up languages percentages
    languages = {}
    if total_files > 0:
        total_matched = sum(lang_file_counts.values())
        if total_matched > 0:
            for lang, count in lang_file_counts.items():
                languages[lang] = round((count / total_matched) * 100, 2)

    # Determine build systems/package managers if empty
    # Prioritise lock-file package managers over default package.json/requirements.txt
    if "pnpm" in package_managers:
        pkg_manager = "pnpm"
    elif "yarn" in package_managers:
        pkg_manager = "yarn"
    elif "poetry" in package_managers:
        pkg_manager = "poetry"
    elif "pipenv" in package_managers:
        pkg_manager = "pipenv"
    elif "npm" in package_managers:
        pkg_manager = "npm"
    elif "pip" in package_managers:
        pkg_manager = "pip"
    elif package_managers:
        pkg_manager = list(package_managers)[0]
    else:
        pkg_manager = None

    if not pkg_manager:
        if "package.json" in [Path(f).name for f in config_files]:
            pkg_manager = "npm"
        elif "requirements.txt" in [Path(f).name for f in config_files]:
            pkg_manager = "pip"
        elif "Cargo.toml" in [Path(f).name for f in config_files]:
            pkg_manager = "cargo"
        elif "pom.xml" in [Path(f).name for f in config_files]:
            pkg_manager = "maven"
        elif "build.gradle" in [Path(f).name for f in config_files]:
            pkg_manager = "gradle"

    build_sys = list(build_systems)[0] if build_systems else None
    if not build_sys:
        if pkg_manager in {"maven", "gradle", "cargo", "poetry"}:
            build_sys = pkg_manager
        elif "Makefile" in [Path(f).name for f in config_files]:
            build_sys = "make"
        elif pkg_manager in {"npm", "yarn", "pnpm"}:
            build_sys = "npm"

    # Build directory tree representation
    directory_tree = build_directory_tree(repo_path, repo_path)

    stats = {
        "total_files": total_files,
        "total_directories": total_dirs,
        "total_lines_of_code": total_loc,
        "file_count_by_language": lang_file_counts
    }

    return RepositoryMetadata(
        repo_name=repo_name,
        git_branch=git_branch,
        git_commit=git_commit,
        languages=languages,
        frameworks=sorted(list(frameworks)),
        package_manager=pkg_manager,
        build_system=build_sys,
        ci_cd=sorted(ci_cd),
        dockerized=dockerized,
        config_files=sorted(config_files),
        directory_tree=directory_tree,
        stats=stats
    )

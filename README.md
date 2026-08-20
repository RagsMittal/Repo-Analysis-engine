# Core Repository Analysis Engine & Living Wiki Generator

The **Core Repository Analysis Engine** is a modular, language-agnostic codebase mapping platform. It scans local directories or public GitHub repositories, builds semantic Knowledge/Dependency Graphs, formats prompt-ready LLM contexts, and compiles living developer wikis powered by local AI models.

This platform serves as the foundational intelligence engine for specification-led product engineering pipelines.

---

## 🚀 Key Features

* **Deterministic Repo Scanner**: Extracts branch information, commit hashes, docker configurations, CI/CD pipelines, package managers, and directory structures.
* **Multi-Language AST Analyzer**: Uses Python's standard `ast` library to extract class hierarchies, methods, function signatures, docstrings, routing patterns (FastAPI/Flask/Django), and ORM models. Uses custom regex tokenizers for JavaScript/TypeScript, Java, and Rust.
* **Knowledge & Dependency Graphs**: Generates semantic relationship nodes/edges and compiles a visual Mermaid.js diagram representing internal package imports.
* **LLM Prompt Builder**: Packages structural data into optimized, copy-pasteable Markdown contexts (`LLM Prompt.md`) ready for consumption by downstream LLM coding agents.
* **AI-Driven Living Wiki**: Integrates with local **LM Studio** endpoints (`http://localhost:1234/v1`) to automatically compose a 5-page developer wiki inside the analyzed repository's `/docs/wiki/` folder.
* **SPA Dashboard**: An interactive, premium glassmorphic dashboard UI to input repositories, visualize trees, and trigger documentation builds.

---

## 📂 Project Structure

```text
brave-nobel/
├── backend/
│   ├── api/            # FastAPI endpoints (main.py) and Dashboard UI (index.html)
│   ├── scanner/        # Metadata scanning and language share stats
│   ├── analyzer/       # Language parsers (Python AST, JS/TS, Java, Rust, Configuration)
│   ├── graph/          # Knowledge graph and dependency graph builders
│   ├── prompts/        # Context prompt packers (builder.py)
│   ├── wiki/           # LM Studio AI wiki generation compiler (generator.py)
│   └── models/         # Pydantic schemas (schemas.py)
├── tests/              # Comprehensive test suite (59+ tests covering all modules)
└── README.md           # Project documentation
```

---

## 🛠️ Getting Started

### 1. Setup Environment & Dependencies
Create a virtual environment and install the required modules:
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
*(Note: `httpx` is used for external API communication).*

### 2. Start the Server
Launch the FastAPI server with auto-reload:
```bash
.venv\Scripts\python.exe -m uvicorn backend.api.main:app --port 8000 --reload
```
Open **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** in your browser to access the dashboard.

### 3. Setup Local AI Wiki (LM Studio)
To generate the AI-driven wiki:
1. Open **LM Studio**.
2. Start the local server on port **`1234`** (Status should show green *Running*).
3. Ensure **"Just-in-Time Model Loading"** is enabled in the settings.
4. Load or download the **`openai/gpt-oss-20b`** model (or another preferred LLM).
5. Press the **"Generate Codebase Wiki"** button on the dashboard.

---

## 🧪 Running Tests
To run the automated test suite and check code coverage:
```bash
.venv\Scripts\python.exe -m pytest --cov=backend tests/
```

---
*Developed as part of the Living Documentation platform.*

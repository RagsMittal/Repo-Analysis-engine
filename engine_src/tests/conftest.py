import pytest
import shutil
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"

@pytest.fixture(scope="session", autouse=True)
def setup_test_fixtures():
    """
    Programmatically creates all test fixture repositories needed for unit and integration testing.
    Cleans them up after the test session.
    """
    # Clean up any old directories
    if FIXTURES_DIR.exists():
        shutil.rmtree(FIXTURES_DIR)
    
    FIXTURES_DIR.mkdir(exist_ok=True)

    # 1. Empty Repository
    empty_dir = FIXTURES_DIR / "empty_repo"
    empty_dir.mkdir(exist_ok=True)
    # Create an empty .git directory so git detection is exercised
    (empty_dir / ".git").mkdir(exist_ok=True)
    (empty_dir / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    refs_dir = empty_dir / ".git" / "refs" / "heads"
    refs_dir.mkdir(parents=True, exist_ok=True)
    (refs_dir / "main").write_text("a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0\n", encoding="utf-8")

    # 2. FastAPI Project (Python, SQLAlchemy, Docker, Env, Git)
    fastapi_dir = FIXTURES_DIR / "fastapi_repo"
    fastapi_dir.mkdir(exist_ok=True)
    (fastapi_dir / ".git").mkdir(exist_ok=True)
    (fastapi_dir / ".git" / "HEAD").write_text("ref: refs/heads/dev\n", encoding="utf-8")
    refs_dir = fastapi_dir / ".git" / "refs" / "heads"
    refs_dir.mkdir(parents=True, exist_ok=True)
    (refs_dir / "dev").write_text("9999999999999999999999999999999999999999\n", encoding="utf-8")

    # requirements.txt
    (fastapi_dir / "requirements.txt").write_text(
        "fastapi==0.100.0\nuvicorn>=0.22.0\nsqlalchemy==2.0.0\npsycopg2-binary\n",
        encoding="utf-8"
    )
    # .env.example
    (fastapi_dir / ".env.example").write_text(
        "PORT=8000\nDATABASE_URL=postgresql://user:pass@localhost:5432/db\nJWT_SECRET=supersecretkey\n",
        encoding="utf-8"
    )
    # Dockerfile
    (fastapi_dir / "Dockerfile").write_text(
        "FROM python:3.11-slim\nWORKDIR /app\nCOPY requirements.txt .\nRUN pip install -r requirements.txt\nCOPY . .\nEXPOSE 8000\nCMD [\"uvicorn\", \"main:app\"]\n",
        encoding="utf-8"
    )
    # Makefile
    (fastapi_dir / "Makefile").write_text(
        "build:\n\tdocker build -t myapp .\nrun:\n\tdocker run -p 8000:8000 myapp\ntest:\n\tpytest\n",
        encoding="utf-8"
    )
    # Code files
    app_dir = fastapi_dir / "app"
    app_dir.mkdir(exist_ok=True)
    
    # main.py (FastAPI Routes)
    (app_dir / "main.py").write_text(
        "from fastapi import FastAPI, Depends\n"
        "from app.models import User\n"
        "from app.database import get_db\n"
        "import os\n\n"
        "app = FastAPI()\n\n"
        "@app.get('/users')\n"
        "async def list_users(limit: int = 10, db = Depends(get_db)):\n"
        "    \"\"\"List all registered users.\"\"\"\n"
        "    return []\n\n"
        "@app.post('/users')\n"
        "def create_user(user_id: str, name: str):\n"
        "    secret = os.environ.get('JWT_SECRET')\n"
        "    return {'id': user_id, 'name': name}\n",
        encoding="utf-8"
    )
    # models.py (SQLAlchemy Models)
    (app_dir / "models.py").write_text(
        "from sqlalchemy import Column, Integer, String, ForeignKey\n"
        "from sqlalchemy.orm import relationship, DeclarativeBase\n\n"
        "class Base(DeclarativeBase):\n"
        "    pass\n\n"
        "class User(Base):\n"
        "    __tablename__ = 'users'\n"
        "    id = Column(Integer, primary_key=True)\n"
        "    name = Column(String(50))\n"
        "    posts = relationship('Post', back_populates='author')\n\n"
        "class Post(Base):\n"
        "    __tablename__ = 'posts'\n"
        "    id = Column(Integer, primary_key=True)\n"
        "    title = Column(String(100))\n"
        "    author_id = Column(Integer, ForeignKey('users.id'))\n"
        "    author = relationship('User', back_populates='posts')\n",
        encoding="utf-8"
    )
    # database.py
    (app_dir / "database.py").write_text(
        "def get_db():\n"
        "    pass\n",
        encoding="utf-8"
    )

    # 3. Next.js Project (JS/TS, Next API Routes, Prisma, Prettier/ESlint)
    next_dir = FIXTURES_DIR / "nextjs_repo"
    next_dir.mkdir(exist_ok=True)
    
    # package.json
    (next_dir / "package.json").write_text(
        "{\n"
        "  \"name\": \"next-app\",\n"
        "  \"dependencies\": {\n"
        "    \"next\": \"13.4.0\",\n"
        "    \"react\": \"18.2.0\",\n"
        "    \"@prisma/client\": \"4.14.0\"\n"
        "  },\n"
        "  \"devDependencies\": {\n"
        "    \"typescript\": \"5.0.4\",\n"
        "    \"eslint\": \"8.40.0\",\n"
        "    \"prettier\": \"2.8.8\"\n"
        "  }\n"
        "}\n",
        encoding="utf-8"
    )
    # tsconfig.json
    (next_dir / "tsconfig.json").write_text("{}", encoding="utf-8")
    # .prettierrc
    (next_dir / ".prettierrc").write_text("{}", encoding="utf-8")
    # .eslintrc.json
    (next_dir / ".eslintrc.json").write_text("{}", encoding="utf-8")
    # docker-compose.yml
    (next_dir / "docker-compose.yml").write_text(
        "version: '3.8'\nservices:\n  web:\n    build: .\n    ports:\n      - '3000:3000'\n  db:\n    image: postgres:15\n",
        encoding="utf-8"
    )
    
    # schema.prisma
    prisma_dir = next_dir / "prisma"
    prisma_dir.mkdir(exist_ok=True)
    (prisma_dir / "schema.prisma").write_text(
        "datasource db {\n"
        "  provider = \"postgresql\"\n"
        "  url      = env(\"DATABASE_URL\")\n"
        "}\n\n"
        "model User {\n"
        "  id    Int    @id @default(autoincrement())\n"
        "  email String @unique\n"
        "  posts Post[]\n"
        "}\n\n"
        "model Post {\n"
        "  id       Int    @id @default(autoincrement())\n"
        "  title    String\n"
        "  authorId Int\n"
        "  author   User   @relation(fields: [authorId], references: [id])\n"
        "}\n",
        encoding="utf-8"
    )
    
    # Pages Router API route
    pages_api_dir = next_dir / "pages" / "api"
    pages_api_dir.mkdir(parents=True, exist_ok=True)
    (pages_api_dir / "hello.ts").write_text(
        "import type { NextApiRequest, NextApiResponse } from 'next'\n"
        "export default function handler(req: NextApiRequest, res: NextApiResponse) {\n"
        "  if (req.method === 'POST') {\n"
        "    // handle post\n"
        "  }\n"
        "  res.status(200).json({ name: 'John Doe' })\n"
        "}\n",
        encoding="utf-8"
    )
    
    # App Router API route
    app_api_dir = next_dir / "app" / "api" / "users"
    app_api_dir.mkdir(parents=True, exist_ok=True)
    (app_api_dir / "route.ts").write_text(
        "import { NextResponse } from 'next/server'\n"
        "export async function GET(request: Request) {\n"
        "  return NextResponse.json([{ id: 1, name: 'Alice' }])\n"
        "}\n"
        "export async function POST(request: Request) {\n"
        "  return NextResponse.json({ success: true })\n"
        "}\n",
        encoding="utf-8"
    )

    # 4. React Project (JS/TS Frontend only)
    react_dir = FIXTURES_DIR / "react_repo"
    react_dir.mkdir(exist_ok=True)
    (react_dir / "package.json").write_text(
        "{\n"
        "  \"name\": \"react-app\",\n"
        "  \"dependencies\": {\n"
        "    \"react\": \"18.2.0\",\n"
        "    \"react-dom\": \"18.2.0\"\n"
        "  }\n"
        "}\n",
        encoding="utf-8"
    )
    src_dir = react_dir / "src"
    src_dir.mkdir(exist_ok=True)
    (src_dir / "Button.tsx").write_text(
        "import React from 'react'\n"
        "export const Button = () => {\n"
        "  return <button>Click me</button>\n"
        "}\n",
        encoding="utf-8"
    )

    # 5. Rust CLI Project
    rust_dir = FIXTURES_DIR / "rust_cli"
    rust_dir.mkdir(exist_ok=True)
    (rust_dir / "Cargo.toml").write_text(
        "[package]\n"
        "name = \"rust_cli\"\n"
        "version = \"0.1.0\"\n"
        "edition = \"2021\"\n\n"
        "[dependencies]\n"
        "tokio = { version = \"1.0\", features = [\"full\"] }\n"
        "serde = \"1.0\"\n",
        encoding="utf-8"
    )
    rust_src = rust_dir / "src"
    rust_src.mkdir(exist_ok=True)
    (rust_src / "main.rs").write_text(
        "use std::collections::HashMap;\n\n"
        "/// A coordinate representing a point in 2D space.\n"
        "pub struct Point {\n"
        "    x: i32,\n"
        "    y: i32,\n"
        "}\n\n"
        "impl Point {\n"
        "    pub fn new(x: i32, y: i32) -> Self {\n"
        "        Point { x, y }\n"
        "    }\n"
        "}\n\n"
        "fn main() {\n"
        "    println!(\"Hello, world!\");\n"
        "}\n",
        encoding="utf-8"
    )

    # 6. Large Repository (For testing depth and limits)
    large_dir = FIXTURES_DIR / "large_repo"
    large_dir.mkdir(exist_ok=True)
    
    # Generate 50 mock files across several subdirectories
    for i in range(10):
        sub = large_dir / f"module_{i}"
        sub.mkdir(exist_ok=True)
        for j in range(5):
            (sub / f"file_{j}.py").write_text(
                f"# Mock Python File {i}_{j}\n"
                f"def func_{i}_{j}():\n"
                f"    pass\n",
                encoding="utf-8"
            )

    yield FIXTURES_DIR

    # Cleanup after session
    if FIXTURES_DIR.exists():
        shutil.rmtree(FIXTURES_DIR)

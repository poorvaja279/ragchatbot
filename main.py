from fastapi import (
    FastAPI,
    File,
    UploadFile,
    HTTPException,
    Depends,
    Request
)
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

from typing import List
import os
import hashlib
from pathlib import Path
import requests
from dotenv import load_dotenv

from pdf_processor import PDFProcessor
from vector_store import VectorStore
from embeddings import EmbeddingGenerator
from auth import (
    auth_manager,
    UserSignup,
    UserSignin,
    TokenResponse,
    UserProfile,
    get_current_user,
    get_current_active_user,
    SecurityMiddleware
)

# =========================
# CLEAN OLD DB (OPTIONAL)
# =========================
if os.path.exists("vector_store.db"):
    os.remove("vector_store.db")

# =========================
# ENV + CONFIG
# =========================
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen3:0.6b"

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# =========================
# APP INIT
# =========================
app = FastAPI(
    title="RAG Pipeline API",
    version="1.0.0"
)

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(SecurityMiddleware)

# =========================
# COMPONENTS
# =========================
pdf_processor = PDFProcessor()
embedding_generator = EmbeddingGenerator()
vector_store = VectorStore()

# =========================
# MODELS
# =========================
class QueryRequest(BaseModel):
    question: str
    model: str = DEFAULT_MODEL
    top_k: int = 5


class QueryResponse(BaseModel):
    answer: str
    sources: List[dict]
    model_used: str

# =========================
# FRONTEND ROUTES
# =========================
@app.get("/")
async def root():
    return FileResponse("home.html")


@app.get("/login.html")
async def login_page():
    return FileResponse("login.html")


@app.get("/signup.html")
async def signup_page():
    return FileResponse("signup.html")


@app.get("/dashboard.html")
async def dashboard_page():
    return FileResponse("dashboard.html")


@app.get("/profile.html")
async def profile_page():
    return FileResponse("profile.html")

# =========================
# AUTH
# =========================
@app.post("/signup", response_model=TokenResponse)
async def signup(user_data: UserSignup, request: Request):
    return await auth_manager.signup(user_data, request)


@app.post("/signin", response_model=TokenResponse)
async def signin(user_data: UserSignin, request: Request):
    return await auth_manager.signin(user_data, request)


@app.post("/logout")
async def logout(current_user: UserProfile = Depends(get_current_user)):
    return {"message": "Logged out successfully"}


@app.get("/profile", response_model=UserProfile)
async def get_profile(current_user: UserProfile = Depends(get_current_user)):
    return current_user

# =========================
# PDF UPLOAD
# =========================
@app.post("/upload-pdf/")
async def upload_pdf(
    file: UploadFile = File(...),
    current_user: UserProfile = Depends(get_current_active_user)
):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files allowed")

    file_path = UPLOAD_DIR / file.filename

    try:
        content = await file.read()

        with open(file_path, "wb") as f:
            f.write(content)

        file_hash = hashlib.md5(content).hexdigest()

        if vector_store.document_exists(file_hash, current_user.id):
            os.remove(file_path)
            return JSONResponse({
                "message": "Document already processed",
                "document_id": file_hash
            })

        chunks = pdf_processor.extract_and_chunk(str(file_path))
        embeddings = embedding_generator.generate_embeddings(chunks)

        document_id = vector_store.store_document(
            document_hash=file_hash,
            filename=file.filename,
            chunks=chunks,
            embeddings=embeddings,
            user_id=current_user.id
        )

        os.remove(file_path)

        print(f"✅ Uploaded: {file.filename} | Chunks: {len(chunks)}")

        return JSONResponse({
            "message": "PDF processed successfully",
            "document_id": document_id,
            "chunks_processed": len(chunks)
        }, status_code=201)

    except Exception as e:
        if file_path.exists():
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=str(e))

# =========================
# QUERY (RAG)
# =========================
@app.post("/query/", response_model=QueryResponse)
async def query_documents(
    request: QueryRequest,
    current_user: UserProfile = Depends(get_current_active_user)
):
    try:
        print("🔍 Query:", request.question)

        query_embedding = embedding_generator.generate_embeddings([request.question])[0]

        similar_chunks = vector_store.search_similar(
            query_embedding,
            top_k=request.top_k,
            user_id=current_user.id
        )

        print("📄 Retrieved chunks:", len(similar_chunks))

        if not similar_chunks:
            raise HTTPException(status_code=404, detail="No relevant documents found")

        context = "\n\n".join(
            f"Source: {c['filename']}\nContent: {c['content']}"
            for c in similar_chunks
        )

        prompt = f"""
Answer the question STRICTLY based on the context.

Formatting rules:
- Give clear and simple sentences
- Use bullet points only if necessary
- Do NOT use markdown symbols like ** or ##
- Do NOT include the word "Sources"
- Keep answer clean and readable

If answer is not found, say exactly:
Not found in document.

Context:
{context}

Question:
{request.question}

Answer:
"""

        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={
                "model": request.model,
                "prompt": prompt,
                "stream": False
            },
            timeout=60
        )

        if response.status_code != 200:
            raise HTTPException(status_code=500, detail=response.text)

        answer = response.json().get("response", "").strip()

        sources = [
            {
                "filename": c["filename"],
                "similarity": round(c["similarity"], 3),
                "preview": c["content"][:200] + "..."
            }
            for c in similar_chunks
        ]

        return QueryResponse(
            answer=answer,
            sources=sources,
            model_used=request.model
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =========================
# RUN
# =========================
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
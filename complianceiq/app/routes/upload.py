from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from app.services.ingestion import extract_text
from app.services.chunker import chunk_text
from app.services.embeddings import generate_embeddings, EmbeddingError
from app.services.vectorstore import store_chunks
from app.services.versioning import register_version
from app.models.schemas import UploadResponse

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
def upload_document(
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    department: str = Form("hr"),
):
    file_bytes = file.file.read()
    text = extract_text(file_bytes, file.filename)

    version_info = register_version(file.filename, text)

    chunks = chunk_text(text, file.filename, doc_type)
    for c in chunks:
        c["metadata"]["department"] = department
        c["metadata"]["version"] = version_info["version"]

    texts = [c["text"] for c in chunks]
    try:
        embeddings = generate_embeddings(texts)
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=f"Embedding service unavailable: {exc}")
    store_chunks(chunks, embeddings)

    return UploadResponse(
        message="Document uploaded and indexed successfully",
        doc_name=file.filename,
        doc_type=doc_type,
        chunks_stored=len(chunks),
        version=version_info["version"],
        is_new_content=version_info["is_new_content"],
    )

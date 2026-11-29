from fastapi import APIRouter
from app.services.rag import query_compliance, compare_documents, analyze_document, chat_about_gap_report
from app.services import sessions, audit
from app.models.schemas import (
    QueryRequest, QueryResponse,
    GapAnalysisRequest, GapAnalysisResponse,
    GapChatRequest, GapChatResponse,
    DocumentAnalysisRequest, DocumentAnalysisResponse
)

router = APIRouter()


@router.post("/session/new")
def create_session():
    sid = sessions.new_session()
    return {"session_id": sid}


@router.post("/query", response_model=QueryResponse)
def query(request: QueryRequest):
    sid = request.session_id or sessions.new_session()
    result = query_compliance(request.question, session_id=sid, department=request.department)
    result["session_id"] = sid
    audit.log_event(
        action="qa_query", question=request.question,
        answer=result.get("answer"), sources=result.get("sources"),
        session_id=sid,
    )
    return QueryResponse(**result)


@router.post("/gap-analysis", response_model=GapAnalysisResponse)
def gap_analysis(request: GapAnalysisRequest):
    sid = request.session_id or sessions.new_session()
    result = compare_documents(request.topic, session_id=sid, department=request.department)
    result["session_id"] = sid
    audit.log_event(
        action="gap_analysis", question=request.topic,
        answer=result.get("gap_analysis"), sources=result.get("sources"),
        session_id=sid,
    )
    return GapAnalysisResponse(**result)


@router.post("/gap-analysis/chat", response_model=GapChatResponse)
def gap_chat(request: GapChatRequest):
    answer = chat_about_gap_report(request.question, request.session_id)
    return GapChatResponse(answer=answer, session_id=request.session_id)


@router.post("/analyze", response_model=DocumentAnalysisResponse)
def analyze(request: DocumentAnalysisRequest):
    result = analyze_document(request.doc_name, request.doc_type)
    return DocumentAnalysisResponse(**result)

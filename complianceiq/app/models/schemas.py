from pydantic import BaseModel

class QueryRequest(BaseModel):
    question: str
    session_id: str | None = None
    department: str | None = None

class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]
    session_id: str | None = None
    faithfulness: dict | None = None

class GapAnalysisRequest(BaseModel):
    topic: str
    session_id: str | None = None
    department: str | None = None

class GapAnalysisResponse(BaseModel):
    gap_analysis: str
    sources: list[str]
    session_id: str | None = None

class GapChatRequest(BaseModel):
    question: str
    session_id: str

class GapChatResponse(BaseModel):
    answer: str
    session_id: str

class UploadResponse(BaseModel):
    message: str
    doc_name: str
    doc_type: str
    chunks_stored: int
    version: int = 1
    is_new_content: bool = True


class ExportRequest(BaseModel):
    title: str
    report_text: str
    sources: list[str] = []
    format: str  # "pdf" or "docx"


class AuditLogEntry(BaseModel):
    id: int
    timestamp: str
    user_email: str | None = None
    department: str | None = None
    action: str
    question: str | None = None
    answer: str | None = None
    sources: str | None = None
    session_id: str | None = None


class DiffRequest(BaseModel):
    topic: str
    policy_doc: str
    current_report: str
    current_version: int

class DocumentAnalysisRequest(BaseModel):
    doc_name: str
    doc_type: str

class RiskClause(BaseModel):
    title: str
    description: str

class DocumentAnalysisResponse(BaseModel):
    doc_name: str
    word_count: int
    doc_category: str
    risk_level: str
    risk_score: int
    summary: str
    key_terms: list[str]
    risk_clauses: list[RiskClause]
    recommendations: list[str]
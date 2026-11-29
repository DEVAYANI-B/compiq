from fastapi import APIRouter
from fastapi.responses import Response
from app.models.schemas import ExportRequest, DiffRequest
from app.services.export import to_pdf_bytes, to_docx_bytes
from app.services import audit
from app.services.vectorstore import index_status
from app.services.versioning import get_previous_report, diff_reports

router = APIRouter()


@router.post("/export")
async def export_report(request: ExportRequest):
    if request.format == "pdf":
        content = to_pdf_bytes(request.title, request.report_text, request.sources)
        media_type = "application/pdf"
        filename = "gap_analysis_report.pdf"
    else:
        content = to_docx_bytes(request.title, request.report_text, request.sources)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        filename = "gap_analysis_report.docx"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit")
async def get_audit_log(limit: int = 200, department: str = None):
    return {"entries": audit.get_recent(limit=limit, department=department)}


@router.get("/audit/export-csv")
async def export_audit_csv():
    csv_data = audit.export_csv()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit_log.csv"'},
    )


@router.post("/diff")
async def diff_gap_report(request: DiffRequest):
    previous = get_previous_report(request.topic, request.policy_doc, request.current_version)
    if not previous:
        return {"diff": "No previous version of this gap report found to compare against."}
    diff_text = diff_reports(previous, request.current_report)
    return {"diff": diff_text}


@router.get("/health/index")
def health_index():
    """Diagnostics for deployments: Qdrant mode, point count, doc list, filter check."""
    return index_status()

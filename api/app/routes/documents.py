from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from .. import document_actions
from ..container import Container, container
from ..models import ExtractRequest, SampleRequest
from ..uploads import MAX_BYTES

router = APIRouter()


@router.post("/documents/sample")
def add_sample(body: SampleRequest, app: Container = Depends(container)):
    return document_actions.add_sample(app.workspace, app.reader, body.application_id, body.sample_id)


@router.post("/documents/upload")
def upload(
    application_id: str = Form(...),
    document_type: str = Form(...),
    file: UploadFile = File(...),
    app: Container = Depends(container),
):
    content = file.file.read(MAX_BYTES + 1)  # one byte over is enough to refuse it
    return document_actions.upload(
        app.workspace, app.reader, application_id, document_type, file.filename or "", content
    )


@router.post("/documents/extract")
def extract(body: ExtractRequest, app: Container = Depends(container)):
    return document_actions.extract(app.workspace, app.reader, body.application_id, body.document_id)


@router.get("/documents/{document_id}/file")
def download(document_id: str, application_id: str, app: Container = Depends(container)):
    document, content = document_actions.file_of(app.workspace, application_id, document_id)
    mime = document["mime_type"]
    inline = mime == "application/pdf" or mime.startswith("image/")
    return Response(
        content,
        media_type="text/plain; charset=utf-8" if mime == "text/plain" else mime,
        headers={
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(document['filename'])}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/documents/{document_id}")
def delete(document_id: str, application_id: str, app: Container = Depends(container)):
    return document_actions.delete(app.workspace, application_id, document_id)

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response

from .. import dialogue, document_actions, field_actions, natural, pdf, services
from ..container import Container, container
from ..messages import t
from ..models import ApplicationRef, CreateApplication, NextQuestion, PatchFields, Resolve
from ..workspace import now

router = APIRouter()


# Local testing only: this lists every application and must be removed or authenticated later.
@router.get("/applications")
def list_applications(app: Container = Depends(container)):
    return [
        {
            "id": record["id"],
            "service_id": record["service_id"],
            "language": record["language"],
            "status": record["status"],
            "applicant_name": (record["state"]["fields"].get("full_name") or {}).get("value"),
            "document_count": record["document_count"],
            "created_at": record["created_at"],
            "updated_at": record["updated_at"],
        }
        for record in app.workspace.store.list_applications()
    ]


@router.post("/application/create")
def create_application(body: CreateApplication, background: BackgroundTasks, app: Container = Depends(container)):
    if body.consent is not True:
        raise HTTPException(400, "Consent is required to start an application")
    service = services.get_service(body.service_id)
    if service is None:
        raise HTTPException(400, "Unknown service_id")
    background.add_task(app.voice.warm, natural.opening_lines(service, body.language))
    return app.workspace.create(service, body.language).public()


@router.post("/application/validate")
def validate(body: ApplicationRef, app: Container = Depends(container)):
    return app.workspace.load(body.application_id).validation()


@router.get("/application/{application_id}")
def get_application(application_id: str, app: Container = Depends(container)):
    return app.workspace.load(application_id).public()


@router.patch("/application/{application_id}/fields")
def patch_fields(application_id: str, body: PatchFields, app: Container = Depends(container)):
    return field_actions.patch_fields(app.workspace, application_id, body.fields)


@router.post("/ai/next-question")
def next_question(body: NextQuestion, app: Container = Depends(container)):
    return dialogue.send_message(app.workspace, app.extractor, body.application_id, body.text, body.channel)


@router.post("/application/{application_id}/fields/{field_id}/resolve")
def resolve(application_id: str, field_id: str, body: Resolve, app: Container = Depends(container)):
    return field_actions.resolve_conflict(
        app.workspace, application_id, field_id, body.choice, body.value, body.note
    )


@router.post("/application/{application_id}/fields/{field_id}/confirm")
def confirm_field(application_id: str, field_id: str, app: Container = Depends(container)):
    return field_actions.confirm_field(app.workspace, application_id, field_id)


@router.post("/application/{application_id}/confirm")
def confirm_application(application_id: str, app: Container = Depends(container)):
    return field_actions.confirm_application(app.workspace, application_id)


@router.post("/application/{application_id}/english")
def add_english(application_id: str, app: Container = Depends(container)):
    """English spellings of details given in Hindi or Marathi."""
    application = app.english.fill(app.workspace, application_id).public()
    return {field_id: field["english"] for field_id, field in application["fields"].items() if field["english"]}


@router.post("/application/{application_id}/generate-pdf")
def generate_pdf(application_id: str, app: Container = Depends(container)):
    workspace = app.workspace
    app.english.fill(workspace, application_id)
    with workspace.locked(application_id):
        application = workspace.load(application_id)
        if application.record["status"] != "confirmed":
            raise HTTPException(409, "Confirm the application before generating the PDF")
        photograph = document_actions.photograph_of(workspace, application)
        content = pdf.render(application.public(), application.service, app.settings.pdf_font_path, photograph)
        workspace.store.save_pdf(application_id, content)
        application.state["pdf_ready"] = True
        application.record["updated_at"] = now()
        workspace.store.update_application(application.record)
    return application.public()


@router.get("/application/{application_id}/pdf")
def get_pdf(application_id: str, app: Container = Depends(container)):
    application = app.workspace.load(application_id)
    content = app.workspace.store.read_pdf(application_id) if application.state["pdf_ready"] else None
    if content is None:
        raise HTTPException(404, "The PDF has not been generated")
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{application_id}.pdf"', "Cache-Control": "no-store"},
    )


@router.post("/application/{application_id}/submit")
def submit(application_id: str, app: Container = Depends(container)):
    application = app.workspace.load(application_id)
    return {"status": "manual_submission_required", "message": t("submit", application.language)}


@router.get("/application/{application_id}/history")
def history(application_id: str, app: Container = Depends(container)):
    app.workspace.load(application_id)
    return app.workspace.store.get_history(application_id)

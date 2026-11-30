import hmac

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request

from ..container import Container, container
from ..messages import t
from ..values import validate_value
from ..whatsapp.events import parse
from ..whatsapp.wati import WatiError

router = APIRouter()


def _check_secret(request: Request, app: Container = Depends(container)) -> None:
    expected = app.settings.wati_webhook_secret
    if app.whatsapp is None or not expected:
        raise HTTPException(503, "WhatsApp is not configured")
    # The middleware moved the secret out of the URL so that access logs never contain it.
    supplied = getattr(request.state, "webhook_secret", "")
    if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(401, "Invalid webhook secret")


@router.post("/whatsapp/webhook", dependencies=[Depends(_check_secret)])
def webhook(background: BackgroundTasks, payload: dict = Body(...), app: Container = Depends(container)):
    message = parse(payload)
    if message is None:
        return {"ok": True, "ignored": True}
    # Stored before acknowledging, so a restart does not lose it; repeats are dropped here.
    if not app.whatsapp.queue.add(message.message_id, message.wa_id, message.to_dict()):
        return {"ok": True, "duplicate": True}
    background.add_task(app.whatsapp.run_pending)
    return {"ok": True}


@router.post("/application/{application_id}/send-whatsapp")
def send_whatsapp(application_id: str, app: Container = Depends(container)):
    application = app.workspace.load(application_id)
    if app.wati is None:
        raise HTTPException(503, "WhatsApp is not configured")
    content = app.workspace.store.read_pdf(application_id) if application.state["pdf_ready"] else None
    if content is None:
        raise HTTPException(409, "Generate the PDF first")
    mobile = application.fields["mobile"]["value"]
    if not mobile or validate_value("phone", mobile)[1]:
        raise HTTPException(409, "The application has no valid mobile number")
    try:
        app.wati.send_file(
            "91" + mobile, f"{application_id}.pdf", content, "application/pdf",
            t("wa_pdf_caption", application.language),
        )
    except WatiError as error:
        raise HTTPException(
            502,
            f"WhatsApp did not accept the file: {error}. If the citizen has not written in the last 24 hours, "
            "ask them to send any WhatsApp message to the service first.",
        ) from None
    return {"status": "sent", "message": t("wa_pdf_sent", application.language)}

from fastapi import APIRouter, Depends, Query

from .. import services
from ..container import Container, container
from ..samples import SAMPLES
from ..stores import StoreError

router = APIRouter()


@router.get("/health")
def health(app: Container = Depends(container), check: str | None = Query(None)):
    result = {
        "ok": True,
        "storage": app.storage,
        "llm": {"provider": app.extractor.provider, "model": app.extractor.model},
        "vision": {"model": getattr(app.reader, "model", None)},
        "whatsapp": {"configured": app.wati is not None},
    }
    if check == "storage":
        # One read that matches nothing: shows whether storage is reachable without touching any record.
        try:
            app.workspace.store.get_application("health-check-no-such-application")
            result["storage_check"] = {"ok": True}
        except StoreError as error:
            result["ok"] = False
            result["storage_check"] = {"ok": False, "error": str(error)}
    return result


@router.get("/services")
def list_services():
    return list(services.all_services().values())


@router.get("/samples")
def list_samples():
    return [{key: sample[key] for key in ("id", "document_type", "label")} for sample in SAMPLES.values()]

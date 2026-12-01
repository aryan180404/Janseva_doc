from fastapi import APIRouter, Depends

from .. import services
from ..container import Container, container
from ..samples import SAMPLES

router = APIRouter()


@router.get("/health")
def health(app: Container = Depends(container)):
    return {
        "ok": True,
        "storage": app.storage,
        "llm": {"provider": app.extractor.provider, "model": app.extractor.model},
        "vision": {"model": getattr(app.reader, "model", None)},
        "whatsapp": {"configured": app.wati is not None},
    }


@router.get("/services")
def list_services():
    return list(services.all_services().values())


@router.get("/samples")
def list_samples():
    return [{key: sample[key] for key in ("id", "document_type", "label")} for sample in SAMPLES.values()]

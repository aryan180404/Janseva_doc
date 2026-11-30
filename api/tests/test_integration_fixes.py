import pytest

from app import services
from app.config import Settings
from app.extractors.rules import RuleExtractor


@pytest.mark.parametrize(
    "language,said,expected",
    [
        ("en", "His name is Ramesh Sharma", "Ramesh Sharma"),
        ("en", "the name is Ramesh Sharma", "Ramesh Sharma"),
        ("hi", "उनका नाम रमेश शर्मा है", "रमेश शर्मा"),
        ("mr", "त्यांचे नाव रमेश शर्मा आहे", "रमेश शर्मा"),
    ],
)
def test_answer_about_another_persons_name_drops_the_lead_in(language, said, expected):
    service = services.get_service("income_certificate")

    result = RuleExtractor().extract(said, language, "guardian_name", service)

    assert result.fields["guardian_name"] == expected


def _oversized_chunks():
    """A body with no declared length, larger than the default limit."""
    for _ in range(40):
        yield b"x" * 10_000


@pytest.mark.parametrize("path", ["/application/create", "/whatsapp/webhook?secret=wrong"])
def test_oversized_chunked_body_is_cut_off(make_api, tmp_path, path):
    api = make_api(
        Settings(
            data_dir=tmp_path / "data",
            wati_api_endpoint="https://wati.example",
            wati_api_token="test-token",
            wati_webhook_secret="s3cret",
        )
    )

    response = api.client.post(path, content=_oversized_chunks(), headers={"content-type": "application/json"})

    assert response.status_code == 413

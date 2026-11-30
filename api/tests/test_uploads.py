import pytest

from app.uploads import MAX_BYTES, UploadError, ascii_name, check_upload, safe_filename

from .conftest import png_bytes


@pytest.mark.parametrize("name", ["a.exe", "a.pdf.exe", "a", "a.gif", ".pdf", "a.docx"])
def test_extension_allow_list(name):
    with pytest.raises(UploadError):
        check_upload(name, b"%PDF-1.4")


@pytest.mark.parametrize(
    "name,content",
    [
        ("a.pdf", b"hello"), ("a.png", b"%PDF-1.4"), ("a.jpg", png_bytes()), ("a.txt", png_bytes()),
        ("a.txt", b"abc\x00def"), ("a.txt", b"\xff\xfe\xfa"), ("a.png", b"\x89PNG\r\n\x1a\nbroken"), ("a.pdf", b""),
    ],
)
def test_content_must_match_extension(name, content):
    with pytest.raises(UploadError):
        check_upload(name, content)


def test_size_limit():
    with pytest.raises(UploadError) as caught:
        check_upload("a.pdf", b"%PDF-" + b"0" * MAX_BYTES)
    assert caught.value.status_code == 413


def test_photograph_accepts_images_only():
    assert check_upload("me.PNG", png_bytes(), "photograph").mime_type == "image/png"
    for name, content in (("me.pdf", b"%PDF-1.4"), ("me.txt", b"hi")):
        with pytest.raises(UploadError):
            check_upload(name, content, "photograph")


def test_file_names_are_sanitised():
    assert safe_filename("../../etc/pa:ss?.PDF") == "pa_ss_.pdf"
    assert safe_filename("C:\\Users\\x\\scan\x00.pdf") == "scan.pdf"
    assert len(safe_filename("x" * 300 + ".pdf")) == 100
    assert ascii_name("निवास प्रमाण.pdf") == "file.pdf"
    assert ascii_name("my scan (1).pdf") == "my_scan_1.pdf"


def test_upload_endpoint(api):
    api.create()
    assert api.upload("residence_proof", "a.exe", b"MZ").status_code == 400
    assert api.upload("residence_proof", "a.pdf", b"not a pdf").json()["detail"].startswith("The file content")
    assert api.upload("identity_proof", "a.pdf", b"%PDF-1.4").status_code == 400
    assert api.upload("photograph", "a.pdf", b"%PDF-1.4").status_code == 400
    assert api.upload("residence_proof", "big.pdf", b"%PDF-" + b"0" * (MAX_BYTES + 200_000)).status_code == 413
    unknown = api.client.post(
        "/documents/upload", data={"application_id": "JS-0000000000000000", "document_type": "photograph"},
        files={"file": ("a.png", png_bytes(), "image/png")},
    )
    assert unknown.status_code == 404
    assert api.get()["documents"] == []


def test_upload_stores_metadata_and_dedupes(api):
    api.create()
    first = api.upload("photograph", "फोटो.png", png_bytes()).json()
    document = first["application"]["documents"][0]
    assert document["channel"] == "web" and document["mime_type"] == "image/png"
    assert document["status"] == "received" and document["filename"] == "फोटो.png"
    assert document["size_bytes"] == len(png_bytes()) and "storage_path" not in document
    again = api.upload("photograph", "other-name.png", png_bytes()).json()
    assert again["document_id"] == first["document_id"] and len(again["application"]["documents"]) == 1
    different = api.upload("photograph", "b.png", png_bytes("blue")).json()
    assert len(different["application"]["documents"]) == 2


def test_images_and_pdfs_need_review_without_a_vision_model(api):
    api.create()
    uploaded = api.upload("residence_proof", "scan.pdf", b"%PDF-1.4 fake").json()
    document = uploaded["application"]["documents"][0]
    assert document["status"] == "needs_review" and document["note"]
    result = api.extract(document["id"])
    assert result["extracted"] == []
    validation = result["application"]["validation"]
    assert "residence_proof" not in validation["missing_documents"]
    assert any(w["field_id"] == "residence_proof" for w in validation["warnings"])


def test_download_headers(api):
    api.create()
    image = api.upload("photograph", "फोटो.png", png_bytes()).json()["document_id"]
    text = api.upload("residence_proof", "a.txt", b"Address: Pune").json()["document_id"]
    inline = api.client.get(f"/documents/{image}/file", params={"application_id": api.id})
    assert inline.content == png_bytes() and inline.headers["content-disposition"].startswith("inline")
    assert inline.headers["x-content-type-options"] == "nosniff"
    attached = api.client.get(f"/documents/{text}/file", params={"application_id": api.id})
    assert attached.headers["content-disposition"].startswith("attachment")
    other = api.create() and api.id
    assert api.client.get(f"/documents/{image}/file", params={"application_id": other}).status_code == 404

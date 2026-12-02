from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.docs.extract import (
    MAX_DOCUMENT_BYTES,
    MAX_DOCUMENT_CHARACTERS,
    DocumentError,
    extract_document,
)


def test_utf8_document_and_truncation() -> None:
    text = "Việc cần làm " * 3_000
    document = extract_document("plan.MD", text.encode("utf-8"))
    assert document.text == text[:MAX_DOCUMENT_CHARACTERS]
    assert document.truncated


@pytest.mark.parametrize(
    ("filename", "content", "code", "status"),
    [
        ("data.txt", b"x" * (MAX_DOCUMENT_BYTES + 1), "DOC_TOO_LARGE", 413),
        ("data.docx", b"text", "DOC_TYPE_UNSUPPORTED", 415),
        ("data.txt", b" \n", "DOC_NO_TEXT", 422),
        ("data.txt", b"\xff", "DOC_INVALID", 422),
        ("data.pdf", b"not a pdf", "DOC_INVALID", 422),
    ],
)
def test_invalid_documents(filename: str, content: bytes, code: str, status: int) -> None:
    with pytest.raises(DocumentError) as error:
        extract_document(filename, content)
    assert error.value.code == code
    assert error.value.status_code == status


def test_empty_pdf_has_no_text() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    data = BytesIO()
    writer.write(data)
    with pytest.raises(DocumentError) as error:
        extract_document("blank.pdf", data.getvalue())
    assert error.value.code == "DOC_NO_TEXT"


def test_extracts_pdf_text() -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 100 Td (Prepare report) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    data = BytesIO()
    writer.write(data)

    assert "Prepare report" in extract_document("plan.pdf", data.getvalue()).text


def test_pdf_boundary_checks_following_page(monkeypatch: pytest.MonkeyPatch) -> None:
    class Page:
        def __init__(self, text: str) -> None:
            self.text = text

        def extract_text(self) -> str:
            return self.text

    class Reader:
        def __init__(self, _content: BytesIO) -> None:
            self.is_encrypted = False
            self.pages = [Page("x" * MAX_DOCUMENT_CHARACTERS), Page("second page")]

    monkeypatch.setattr("app.docs.extract.PdfReader", Reader)
    document = extract_document("plan.pdf", b"pdf")
    assert len(document.text) == MAX_DOCUMENT_CHARACTERS
    assert document.truncated

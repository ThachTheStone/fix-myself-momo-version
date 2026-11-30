from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_CHARACTERS = 30_000


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    truncated: bool


class DocumentError(ValueError):
    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def extract_document(filename: str, content: bytes) -> ExtractedDocument:
    """Extract UTF-8 text or PDF text without logging document contents."""
    if len(content) > MAX_DOCUMENT_BYTES:
        raise DocumentError("DOC_TOO_LARGE", "Tài liệu vượt quá 2 MB.", 413)

    extension = PurePath(filename).suffix.lower()
    if extension not in {".md", ".txt", ".pdf"}:
        raise DocumentError("DOC_TYPE_UNSUPPORTED", "Định dạng tài liệu không được hỗ trợ.", 415)

    try:
        if extension == ".pdf":
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise DocumentError("DOC_INVALID", "Không thể đọc PDF được mã hóa.", 422)
            parts = []
            length = 0
            for page in reader.pages:
                part = page.extract_text() or ""
                if parts:
                    length += 1
                parts.append(part)
                length += len(part)
                if length > MAX_DOCUMENT_CHARACTERS:
                    break
            text = "\n".join(parts)
        else:
            text = content.decode("utf-8-sig")
    except (UnicodeDecodeError, PdfReadError, ValueError) as exc:
        if isinstance(exc, DocumentError):
            raise
        raise DocumentError("DOC_INVALID", "Không thể đọc nội dung tài liệu.", 422) from exc

    if not text.strip():
        raise DocumentError("DOC_NO_TEXT", "Tài liệu không có văn bản.", 422)

    return ExtractedDocument(
        text=text[:MAX_DOCUMENT_CHARACTERS],
        truncated=len(text) > MAX_DOCUMENT_CHARACTERS,
    )

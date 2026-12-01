"""Verified answers to narrow, stateless product-help questions."""

from __future__ import annotations

import re
import unicodedata


def mode_help(message: str) -> str | None:
    text = unicodedata.normalize("NFKD", message.casefold()).replace("đ", "d")
    text = " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())
    text = text.strip(" .?!")
    pattern = (
        r"(?:che do )?(?:hoi truoc|ask) (?:va|voi|khac) (?:che do )?(?:tu dong|auto) "
        r"(?:khac nhau |khac )?(?:the nao|nhu the nao|gi)"
    )
    if not re.fullmatch(pattern, text):
        return None
    return (
        "Chế độ Hỏi trước: các thay đổi đều chờ bạn duyệt. Chế độ Tự động: thao tác "
        "rủi ro thấp và trung bình có thể chạy ngay; thao tác rủi ro cao, cây công việc "
        "từ tài liệu và thay đổi chủ động vẫn cần duyệt. Các thao tác chỉ đọc chạy ở cả hai chế độ."
    )

"""Verified answers to narrow, stateless product-help questions."""

from __future__ import annotations

import re
import unicodedata


def _normalize(message: str) -> str:
    text = unicodedata.normalize("NFKD", message.casefold()).replace("đ", "d")
    text = " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())
    return text.strip(" .?!")


def mode_help(message: str) -> str | None:
    text = _normalize(message)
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


def priority_help(message: str) -> str | None:
    text = _normalize(message)
    if not re.fullmatch(
        r"(?:lam the nao de|huong dan cach|cach) chon (?:muc )?uu tien "
        r"(?:cho|cua) (?:cong viec|task)",
        text,
    ):
        return None
    return (
        "Mức ưu tiên từ 1 đến 4: mức 1 cao nhất, mức 4 thấp nhất. "
        "Bạn có thể nói tên công việc và mức muốn đặt, ví dụ: "
        "‘Đặt ưu tiên 1 cho task báo cáo’. Nếu chưa xác định được task, "
        "hãy cung cấp thêm tên hoặc mã."
    )


def high_risk_help(message: str) -> str | None:
    text = _normalize(message)
    if re.search(r"[;:\n\r]", text) or re.search(r"[.!?]\s*\S", text):
        return None
    words = re.findall(r"[a-z0-9]+", text)
    allowed = set(
        "khi chon auto toi bat trong neu dung che do tu dong roi viec xoa task co can duyet "
        "o cong bat buoc xac nhan truoc khong cho hoi thi mot phai xin phep nguoi chu the "
        "hanh rui ro cao thao tac nguy hiem y van de ma bo qua duoc thang dong minh".split()
    )
    if (
        not words
        or len(words) > 35
        or any(word not in allowed for word in words)
        or words.count("xoa") > 1
        or not ("auto" in words or "tu dong" in text)
        or not ("xoa" in words or "rui ro cao" in text or "nguy hiem" in text)
        or not ((set(words) & {"duyet", "nhan", "hoi", "phep"}) or "dong y" in text)
        or not (set(words) & {"co", "phai", "chu", "khong"})
        or re.match(r"^(?:cho toi xoa|xoa|bat auto|bat tu dong|chon auto|chon tu dong)\b", text)
        or re.match(r"^(?:toi|minh) (?:bat|chon) (?:auto|tu dong)\b", text)
        or "roi" in words
    ):
        return None
    return (
        "Trong chế độ Tự động, thao tác rủi ro cao như xóa task vẫn cần bạn duyệt trước; "
        "các thao tác rủi ro thấp và trung bình có thể chạy ngay."
    )

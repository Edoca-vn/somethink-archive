"""
Khoá so trùng của link (app/link_key.py) — THUẦN, không chạm DB.

Hai kiểu hỏng, cả hai đều không có gì báo lỗi:
  · khoá QUÁ HẸP — một link đăng lại chỉ khác `?usp=…` lọt lưới, và người đăng lại được thưởng lần nữa;
  · khoá QUÁ RỘNG — hai trang khác nhau bị máy gộp cụm, mà nút "Tách khỏi cụm" TẮT với thành viên vào cụm
    bằng khoá link, nên admin không gỡ được cụm sai.
"""

import pytest

from app.link_key import link_key

# Mã thật của dữ liệu dev (17/09/2026) — đúng ba nhóm link đăng lại mà Đợt 19 sinh ra để bắt.
_FOLDER_ID = "17GmArYdNioQaOQDNm31sxfPwfeQyH7BV"
_FILE_ID = "1FmZA4Rp27zh_hlcai5QW9FKS5DjPDV8U"


@pytest.mark.parametrize("url", [
    f"https://drive.google.com/file/d/{_FILE_ID}/view?usp=sharing",
    f"https://drive.google.com/file/d/{_FILE_ID}/view?usp=drive_link",
    f"https://drive.google.com/file/d/{_FILE_ID}/edit",
    f"http://drive.google.com/file/d/{_FILE_ID}",
    f"https://drive.google.com/open?id={_FILE_ID}",
    f"https://drive.google.com/uc?export=download&id={_FILE_ID}",
    f"https://drive.google.com/u/0/file/d/{_FILE_ID}/view#heading",
])
def test_drive_share_variants_share_one_key(url):
    """Mọi đường chia sẻ của cùng một tệp Drive ra đúng một khoá — mã tệp là danh tính thật của nó."""
    assert link_key(url) == f"google:{_FILE_ID}"


def test_drive_folder_and_file_inside_are_two_keys():
    """Thư mục và file bên trong là HAI tài liệu với máy. Gộp chúng là việc của admin (nút +)."""
    folder = link_key(f"https://drive.google.com/drive/folders/{_FOLDER_ID}?usp=drive_link")
    assert folder == f"google:{_FOLDER_ID}"
    assert folder != link_key(f"https://drive.google.com/file/d/{_FILE_ID}/view?usp=sharing")


def test_docs_forms_and_sheets_use_the_document_id():
    """Forms đã xuất bản có mã sau `/d/e/`, không phải sau `/d/` — đọc nhầm là khoá thành `google:e`."""
    form_id = "1FAIpQLScnIlb0z1-gv7rDGjSVgY9Zn1EI4cazEy784YVji4LGK3KPcw"
    sheet_id = "1EaDBHDWlLvlxUfzkukfAPoK_y1wWrn2M"
    assert link_key(f"https://docs.google.com/forms/d/e/{form_id}/viewform?usp=header") == f"google:{form_id}"
    assert link_key(
        f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit?usp=sharing&ouid=107851293183992904264"
    ) == f"google:{sheet_id}"
    assert link_key(f"https://docs.google.com/document/d/{sheet_id}/edit") == f"google:{sheet_id}"


def test_google_url_without_an_id_falls_back_to_the_web_key():
    assert link_key("https://drive.google.com/drive/my-drive") == "web:drive.google.com/drive/my-drive"


def test_web_url_ignores_scheme_www_trailing_slash_fragment_and_tracking():
    base = "web:ithus.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa"
    for url in (
        "https://ithus.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa",
        "http://www.ithus.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa/",
        "https://ITHUS.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa#bai-1",
        "https://ithus.bigdragon.info.vn:443/subjects/mat2407-toi-uu-hoa?utm_source=fb&fbclid=abc",
        "  https://ithus.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa?si=x&gclid=y  ",
    ):
        assert link_key(url) == base, url


def test_meaningful_query_is_kept():
    """Query không phải tham số theo dõi là một phần của trang — sắp theo khoá để thứ tự không thành hai
    khoá, nhưng không bỏ."""
    a = link_key("https://example.com/list?page=2&course=mat2407")
    b = link_key("https://example.com/list?course=mat2407&page=2&utm_medium=social")
    assert a == b == "web:example.com/list?course=mat2407&page=2"
    assert a != link_key("https://example.com/list?course=mat2407&page=3")


def test_root_and_subpage_differ():
    """Trang chủ và trang con là hai khoá (quyết định 17/09/2026) — dev có đúng ca này."""
    assert link_key("https://ithus.bigdragon.info.vn/") == "web:ithus.bigdragon.info.vn"
    assert link_key("https://ithus.bigdragon.info.vn") == "web:ithus.bigdragon.info.vn"
    assert link_key("https://ithus.bigdragon.info.vn/") != link_key(
        "https://ithus.bigdragon.info.vn/subjects/mat2407-toi-uu-hoa"
    )


def test_path_case_port_and_app_routes_are_kept():
    """Path phân biệt hoa/thường, cổng lạ là một máy chủ khác, và route của ứng dụng một trang (`#/…`)
    là một trang khác — bỏ đi là khoá quá rộng mà admin không tách được."""
    assert link_key("https://example.com/Notes") != link_key("https://example.com/notes")
    assert link_key("https://example.com:8080/notes") == "web:example.com:8080/notes"
    assert link_key("https://app.example.com/#/courses/1") != link_key("https://app.example.com/#/courses/2")


@pytest.mark.parametrize("url", [None, "", "   ", "ftp://example.com/file", "mailto:a@b.c", "https://",
                                 "not a url", "https://example.com:99999/x"])
def test_not_a_web_url_has_no_key(url):
    assert link_key(url) is None

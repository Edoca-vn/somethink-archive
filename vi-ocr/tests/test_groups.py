from corpus.groups import (containment, group_docs, group_subject, name_key, normalize_text, pick_duplicates,
                           shingles)

BOILERPLATE = "đại học quốc gia hà nội trường đại học khoa học tự nhiên"


def passage(tag, n=12):
    return " ".join(f"{tag}{i}" for i in range(n))


def test_normalize_text():
    assert normalize_text("Đề thi: **Câu 1**  $x$ #") == "de thi: cau 1 x"


def test_shingles():
    assert shingles("a b c d e f", 5) == {"a b c d e", "b c d e f"}
    assert shingles("a b c", 5) == set()


def test_name_key_strips_copy_counters_only():
    assert name_key("K/Đề thi/Giải tích 1/Cuối kì hè (2023-2024)(1).jpg") == ("Giải tích 1", "Cuối kì hè (2023-2024)")
    assert name_key("K/Đề thi/Giải tích 1/Cuối kì hè (2023-2024).pdf") == ("Giải tích 1", "Cuối kì hè (2023-2024)")
    assert name_key("K/Đề thi/Giải tích 1/Cuối kì (2023)(2).jpg") == ("Giải tích 1", "Cuối kì (2023)")
    assert name_key("seed/5c4d.jpg") == ("seed", "5c4d")


def test_containment():
    assert containment({"a", "b"}, {"a", "b", "c", "d"}) == 1.0
    assert containment(set(), {"a"}) == 0.0


def test_group_docs_by_content_and_by_name_but_not_by_boilerplate():
    texts = {
        "K/D/Giải tích 1/A.jpg": BOILERPLATE + " " + passage("a"),
        "K/D/Giải tích 1/B.jpg": BOILERPLATE + " " + passage("a"),   # cùng đề, ảnh chụp khác
        "K/D/Đại số/C.jpg": BOILERPLATE + " " + passage("c"),
        "K/D/Đại số/C(1).jpg": passage("x"),                         # cùng tên, chữ khác
        "K/D/Đại số/E.jpg": BOILERPLATE + " " + passage("e"),
        "K/D/Xác suất/F.jpg": BOILERPLATE + " " + passage("f"),
        "K/D/Xác suất/G.jpg": BOILERPLATE + " " + passage("g"),
    }
    assert group_docs(texts) == [
        ["K/D/Giải tích 1/A.jpg", "K/D/Giải tích 1/B.jpg"],
        ["K/D/Xác suất/F.jpg"],
        ["K/D/Xác suất/G.jpg"],
        ["K/D/Đại số/C(1).jpg", "K/D/Đại số/C.jpg"],
        ["K/D/Đại số/E.jpg"],
    ]


def test_pick_duplicates_keeps_the_reviewed_copy():
    docs = [("GT1/Cuối kì hè (1).jpg", "h1", 0), ("seed/5c4d.jpg", "h1", 3), ("GT1/Khác.jpg", "h2", 0)]
    assert pick_duplicates(docs) == {"GT1/Cuối kì hè (1).jpg": "seed/5c4d.jpg"}


def test_pick_duplicates_tie_keeps_the_smaller_path():
    assert pick_duplicates([("b.jpg", "h", 1), ("a.jpg", "h", 1)]) == {"b.jpg": "a.jpg"}


def test_group_subject_ignores_seed():
    assert group_subject(["seed/x.jpg", "K/D/Giải tích 1/a.jpg"]) == "Giải tích 1"
    assert group_subject(["seed/x.jpg"]) == "seed"

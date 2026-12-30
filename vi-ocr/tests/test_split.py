from corpus.split import budgets, choose_splits


def group(i, subject, stratum="photo", reviewable=20, kinds=None):
    return {"id": f"g{i:03d}", "subject": subject, "kinds": set(kinds or [stratum]), "stratum": stratum,
            "reviewable": reviewable}


GROUPS = (
    [group(i, f"môn {i % 5}") for i in range(1, 31)]
    + [group(i, f"môn {i % 3}", "scan_pdf", 30) for i in range(31, 37)]
    + [group(37, "môn to", "scan_pdf", 60)]
    + [group(38, "môn 0", "digital_pdf", kinds=["digital_pdf"]), group(39, "môn 1", kinds=["photo", "digital_pdf"])]
)
ARGS = dict(seed=2026, test_blocks=150, val_blocks=100, scan_share=0.2, overshoot=10)


def blocks(split_of, name, stratum):
    return sum(g["reviewable"] for g in GROUPS if split_of[g["id"]] == name and g["stratum"] == stratum)


def test_budgets():
    assert budgets(250, 0.2) == {"photo": 200, "scan_pdf": 50}
    assert budgets(200, 0.2) == {"photo": 160, "scan_pdf": 40}


def test_same_seed_same_split():
    assert choose_splits(GROUPS, **ARGS) == choose_splits(GROUPS, **ARGS)


def test_each_source_kind_fills_its_own_budget():
    split_of = choose_splits(GROUPS, **ARGS)
    assert blocks(split_of, "test", "photo") == 120
    assert blocks(split_of, "test", "scan_pdf") == 30
    assert blocks(split_of, "val", "photo") == 80
    assert blocks(split_of, "val", "scan_pdf") == 30   # 20 + tối đa 10 block vượt


def test_oversized_and_digital_groups_stay_in_train():
    split_of = choose_splits(GROUPS, **ARGS)
    assert split_of["g037"] == split_of["g038"] == split_of["g039"] == "train"


def test_round_robin_spreads_test_over_subjects():
    split_of = choose_splits(GROUPS, **ARGS)
    assert len({g["subject"] for g in GROUPS if split_of[g["id"]] == "test" and g["stratum"] == "photo"}) == 5

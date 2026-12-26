from arb.engine import Engine
from arb.report import enter, load, pick, report
from tests.test_engine import NOW, make

H = 3600


def row(found, match, profit=2.0, lived=200, start=0, bad=False):
    return {"found": found, "lived": lived, "match": match, "profit": profit, "bad": bad, "legs": "x", "start": start}


def test_one_real_arb_per_match():
    rows = [row(5, "A"), row(5, "A", 3), row(9, "A", 9), row(6, "B", lived=20), row(7, "C", bad=True), row(8, "D", 1), row(99, "E")]
    assert [(r["match"], r["profit"]) for r in pick(rows, 0, 50, 60)] == [("A", 3), ("D", 1)]


def test_bank_is_busy_until_match_ends():
    rows = [row(i, str(i), start=H) for i in range(6)] + [row(5 * H, "late", start=9 * H)]
    assert [r["match"] for r in enter(rows, 1000, 5000)] == ["0", "1", "2", "3", "4", "late"]
    rows = [row(i * H, str(i)) for i in range(9)]              # старі рядки без часу початку: гроші не повертаються
    assert len(enter(rows, 1000, 5000)) == 5


def test_report_reads_what_engine_writes(tmp_path):
    e = make(tmp_path)
    e.recompute(NOW), e.recompute(NOW + 170), e.recompute(NOW + 190)
    with (tmp_path / "h.csv").open("a") as f:                  # рядок, записаний до появи часу початку
        f.write(f"{NOW + 5},400,0,tennis,Old - Row,result,1.5,0,x\n")
    a, old = load(tmp_path / "h.csv")
    assert (a["profit"], a["lived"], a["start"], old["start"]) == (5.0, 190, NOW + 3600, 0)
    text = report([a, old], NOW + H)
    assert "від 2 хв: вилок 2, вистачило б грошей на 2: +65 ₴" in text and "від 5 хв: вилок 1" in text
    assert report([], NOW) == "Історія ще порожня."

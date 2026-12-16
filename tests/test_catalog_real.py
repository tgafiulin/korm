from pathlib import Path

from korm.catalog import iter_slots, load_catalog

ROOT = Path(__file__).parent.parent


def test_real_catalog_loads_and_has_all_lines():
    c = load_catalog(ROOT / "catalog.toml")
    assert [l.id for l in c.lines] == ["bosch-adult", "bosch-light", "bosch-senior", "bosch-junior",
        "bosch-sensitive", "rc-mini-digestive", "rc-medium-digestive", "rc-renal"]
    slots = {s for s, *_ in iter_slots(c)}
    assert "bosch-adult/lamb-rice/15" in slots and "rc-renal/renal-select/2" in slots
    assert {l.dog for l in c.lines if l.dog} == {"Дюка", "Барби", "Тома", "Тумана"}


def test_real_catalog_sets_and_royal_canin_maker():
    c = load_catalog(ROOT / "catalog.toml")
    sets = {s for s, _, _, w in iter_slots(c) if w.is_set}
    assert sets == {
        "bosch-adult/lamb-rice/5 × 3 кг", "bosch-senior/senior/5 × 2,5 кг",
        "bosch-adult/lamb-rice/15 + 3 кг", "bosch-adult/lamb-rice/2 × 15 кг", "bosch-adult/lamb-rice/3 × 15 кг",
        "bosch-junior/lamb-rice/3 × 15 кг",
        "bosch-sensitive/lamb-rice/15 + 3 кг", "bosch-sensitive/lamb-rice/3 × 15 кг",
    }
    for _, line, _, w in iter_slots(c):
        for s in w.sources:
            if s.site == "onliner":
                assert s.maker == ("royalcanin" if line.id.startswith("rc-") else "boschpet")


def test_senior_bags_2_5_and_12_5_pack_of_5_is_a_set():
    c = load_catalog(ROOT / "catalog.toml")
    senior = [(s, w.is_set) for s, line, _, w in iter_slots(c) if line.id == "bosch-senior"]
    assert senior == [("bosch-senior/senior/2.5", False), ("bosch-senior/senior/12.5", False),
                      ("bosch-senior/senior/5 × 2,5 кг", True)]


def test_stox_cards_for_sensitive_and_every_catalog_site_has_a_fetcher():
    from korm.catalog import SITES
    from korm.runner import make_fetchers
    c = load_catalog(ROOT / "catalog.toml")
    stox = sorted(s for s, _, _, w in iter_slots(c) for r in w.sources if r.site == "stox")
    assert stox == ["bosch-sensitive/lamb-rice/15", "bosch-sensitive/lamb-rice/3"]
    fetchers, close = make_fetchers()
    try:
        assert set(SITES) - {"ozon"} == set(fetchers)
    finally:
        close()

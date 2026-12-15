from pathlib import Path

import pytest

from korm.catalog import CatalogError, catalog_to_json, iter_slots, load_catalog

FIXTURES = Path(__file__).parent / "fixtures"


def _toml(tmp_path, weights_block):
    text = f'''
[[line]]
id = "bosch-adult"
title = "Bosch Adult"
note = "n"
  [[line.flavor]]
  id = "lamb-rice"
  name = "Ягнёнок и рис"
  en = "Lamb & Rice"
{weights_block}
'''
    path = tmp_path / "c.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_small_catalog():
    c = load_catalog(FIXTURES / "catalog_small.toml")
    slots = [s for s, *_ in iter_slots(c)]
    assert slots == ["bosch-adult/lamb-rice/3", "bosch-adult/lamb-rice/15", "bosch-adult/lamb-rice/3 × 15 кг"]
    line = c.lines[0]
    assert line.title == "Bosch Adult" and line.dog is None
    assert line.flavors[0].weights[2].is_set is True
    wb = line.flavors[0].weights[1].sources[1]
    assert wb.site == "wildberries" and wb.id == 1479184869


@pytest.mark.parametrize("snippet, words", [
    ('sources = [{ site = "ebay", url = "x" }]', ["bosch-adult", "lamb-rice", "15", "ebay"]),
    ('sources = [{ site = "onliner" }]', ["bosch-adult", "lamb-rice", "15", "key"]),
    ('sources = [{ site = "kormbosch", url = "https://x/" }]', ["bosch-adult", "lamb-rice", "15", "option"]),
    ('sources = [{ site = "wildberries" }]', ["bosch-adult", "lamb-rice", "15", "id"]),
])
def test_catalog_errors_name_the_place(tmp_path, snippet, words):
    path = _toml(tmp_path, f"    [[line.flavor.weight]]\n    kg = 15\n    {snippet}\n")
    with pytest.raises(CatalogError) as e:
        load_catalog(path)
    assert all(w in str(e.value) for w in words)


def test_duplicate_slot_is_error(tmp_path):
    block = '    [[line.flavor.weight]]\n    kg = 15\n    sources = []\n' * 2
    path = _toml(tmp_path, block)
    with pytest.raises(CatalogError, match="повтор"):
        load_catalog(path)


def test_broken_toml_is_catalog_error(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text("[[line]\nid=", encoding="utf-8")
    with pytest.raises(CatalogError):
        load_catalog(path)


def test_catalog_to_json_has_slots_and_string_kg():
    j = catalog_to_json(load_catalog(FIXTURES / "catalog_small.toml"))
    w = j["lines"][0]["flavors"][0]["weights"][1]
    assert w["slot"] == "bosch-adult/lamb-rice/15" and w["kg"] == "15"
    assert w["ozon"] == ["https://ozon.by/product/bosch-adult-lamb-rice-15-kg-123456/"]
    s = j["lines"][0]["flavors"][0]["weights"][2]
    assert s["set"] is True and s["label"] == "3 × 15 кг"

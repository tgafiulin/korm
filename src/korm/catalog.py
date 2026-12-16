"""Каталог: что отслеживаем. Линия → вкус → вес → карточки площадок (catalog.toml)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterator

# площадка → обязательные поля карточки
SITES: dict[str, tuple[str, ...]] = {
    "onliner": ("key",),
    "lix": ("url",),
    "amd": ("url",),
    "kormbosch": ("url", "option"),
    "zoobazar": ("url", "query"),
    "wildberries": ("id",),
    "stox": ("url",),
    "ozon": ("url",),
}
REF_FIELDS = ("site", "key", "maker", "url", "id", "option", "query")


class CatalogError(ValueError):
    """Ошибка в catalog.toml; текст называет линию/вкус/вес."""


@dataclass(frozen=True)
class SourceRef:
    site: str
    key: str | None = None
    maker: str = "boschpet"
    url: str | None = None
    id: int | None = None
    option: str | None = None
    query: str | None = None


@dataclass(frozen=True)
class Weight:
    kg: Decimal
    label: str | None
    is_set: bool
    sources: tuple[SourceRef, ...]


@dataclass(frozen=True)
class Flavor:
    id: str
    name: str
    en: str
    weights: tuple[Weight, ...]


@dataclass(frozen=True)
class Line:
    id: str
    title: str
    note: str
    dog: str | None
    flavors: tuple[Flavor, ...]


@dataclass(frozen=True)
class Catalog:
    lines: tuple[Line, ...]


def kg_str(kg: Decimal) -> str:
    """15 → "15", 12.5 → "12.5"."""
    s = format(kg.normalize(), "f")
    return s


def slot_id(line: Line, flavor: Flavor, weight: Weight) -> str:
    tail = weight.label if weight.label else kg_str(weight.kg)
    return f"{line.id}/{flavor.id}/{tail}"


def iter_slots(c: Catalog) -> Iterator[tuple[str, Line, Flavor, Weight]]:
    for line in c.lines:
        for flavor in line.flavors:
            for weight in flavor.weights:
                yield slot_id(line, flavor, weight), line, flavor, weight


def _req(d: dict, field: str, where: str) -> str:
    v = d.get(field)
    if not isinstance(v, str) or not v.strip():
        raise CatalogError(f"{where}: нет поля «{field}»")
    return v


def _kg(raw, where: str) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        raise CatalogError(f"{where}: нет веса «kg»")
    try:
        # float из TOML переводим через str: 12.5 → "12.5", без двоичного мусора
        kg = Decimal(str(raw))
    except InvalidOperation as e:
        raise CatalogError(f"{where}: вес «kg» не число: {raw!r}") from e
    if kg <= 0:
        raise CatalogError(f"{where}: вес «kg» должен быть больше нуля")
    return kg


def _source(raw: dict, where: str) -> SourceRef:
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: карточка площадки должна быть таблицей {{ site = ... }}")
    site = raw.get("site")
    if site not in SITES:
        raise CatalogError(f"{where}: неизвестная площадка «{site}» (можно: {', '.join(SITES)})")
    extra = set(raw) - set(REF_FIELDS)
    if extra:
        raise CatalogError(f"{where}, {site}: лишние поля {', '.join(sorted(extra))}")
    for field in SITES[site]:
        v = raw.get(field)
        if field == "id":
            if not isinstance(v, int) or isinstance(v, bool):
                raise CatalogError(f"{where}, {site}: нет числового поля «id»")
        elif not isinstance(v, str) or not v.strip():
            raise CatalogError(f"{where}, {site}: нет поля «{field}»")
    return SourceRef(**{k: raw[k] for k in REF_FIELDS if k in raw})


def load_catalog(path: Path) -> Catalog:
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise CatalogError(f"{path}: ошибка синтаксиса TOML: {e}") from e
    except OSError as e:
        raise CatalogError(f"{path}: не удалось прочитать: {e}") from e

    lines: list[Line] = []
    seen_slots: set[str] = set()
    seen_lines: set[str] = set()
    for i, rl in enumerate(data.get("line", []), 1):
        lid = _req(rl, "id", f"линия №{i}")
        if lid in seen_lines:
            raise CatalogError(f"{lid}: повтор id линии")
        seen_lines.add(lid)
        title = _req(rl, "title", lid)
        flavors: list[Flavor] = []
        for rf in rl.get("flavor", []):
            fid = _req(rf, "id", f"{lid}/?")
            fwhere = f"{lid}/{fid}"
            weights: list[Weight] = []
            for rw in rf.get("weight", []):
                label = rw.get("label")
                wwhere = f"{fwhere}/{label or rw.get('kg', '?')}"
                kg = _kg(rw.get("kg"), wwhere)
                sources = tuple(_source(s, wwhere) for s in rw.get("sources", []))
                w = Weight(kg=kg, label=label, is_set=bool(rw.get("set", False)), sources=sources)
                weights.append(w)
            flavor = Flavor(id=fid, name=_req(rf, "name", fwhere), en=rf.get("en", ""), weights=tuple(weights))
            flavors.append(flavor)
        line = Line(id=lid, title=title, note=rl.get("note", ""), dog=rl.get("dog"), flavors=tuple(flavors))
        for flavor in line.flavors:
            for w in flavor.weights:
                s = slot_id(line, flavor, w)
                if s in seen_slots:
                    raise CatalogError(f"{s}: повтор позиции (одинаковый вес без разных подписей label)")
                seen_slots.add(s)
        lines.append(line)
    if not lines:
        raise CatalogError(f"{path}: нет ни одной линии [[line]]")
    return Catalog(lines=tuple(lines))


def catalog_to_json(c: Catalog) -> dict:
    """Каталог для страницы: data/catalog.json."""
    return {
        "lines": [
            {
                "id": line.id,
                "title": line.title,
                "note": line.note,
                "dog": line.dog,
                "flavors": [
                    {
                        "id": flavor.id,
                        "name": flavor.name,
                        "en": flavor.en,
                        "weights": [
                            {
                                "slot": slot_id(line, flavor, w),
                                "kg": kg_str(w.kg),
                                "label": w.label,
                                "set": w.is_set,
                                "ozon": [s.url for s in w.sources if s.site == "ozon"],
                            }
                            for w in flavor.weights
                        ],
                    }
                    for flavor in line.flavors
                ],
            }
            for line in c.lines
        ]
    }


def people_url(ref: SourceRef) -> str:
    """Ссылка для людей, которую получают предложения этой карточки."""
    if ref.site == "onliner":
        return f"https://catalog.onliner.by/foodfordog/{ref.maker}/{ref.key}#prices"
    if ref.site == "wildberries":
        return f"https://www.wildberries.by/catalog/{ref.id}/detail.aspx"
    return ref.url or ""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import korm.cli as cli
from korm.sources.base import Offer


def test_run_passes_force_and_repo(monkeypatch, tmp_path):
    seen = {}

    def fake_run(repo, force, deps):
        seen.update(repo=repo, force=force, deps=deps)
        return 0
    monkeypatch.setattr(cli, "run", fake_run)
    assert cli.main(["run", "--force", "--repo", str(tmp_path)]) == 0
    assert seen["repo"] == tmp_path and seen["force"] is True
    assert (tmp_path / "logs" / "collect.log").exists()


def test_default_repo_is_project_root():
    assert (cli.DEFAULT_REPO / "catalog.toml").exists()


def test_probe_prints_offers(monkeypatch, capsys):
    class F:
        def fetch(self, ref, slot, now):
            assert ref.site == "lix" and ref.url == "https://lix.by/x/"
            return [Offer(slot=slot, site="lix", shop="Lix", price=Decimal("48.00"), in_stock=True,
                          url=ref.url, checked_at=now)]
    monkeypatch.setattr(cli, "make_fetchers", lambda: ({"lix": F()}, lambda: None))
    assert cli.main(["probe", "lix", json.dumps({"url": "https://lix.by/x/"})]) == 0
    out = capsys.readouterr().out
    assert "Lix" in out and "48.00" in out


def test_probe_bad_json_is_error(capsys):
    assert cli.main(["probe", "lix", "{oops"]) == 2


def test_probe_unknown_site_is_error(capsys):
    assert cli.main(["probe", "ebay", "{}"]) == 2

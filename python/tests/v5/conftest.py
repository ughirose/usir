"""Shared requirements for v5 tests that read data outside git."""
import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[3] / "data"


def _required_cache_files():
    for manifest, genre, prefix in (
        ("aozora_manifest.json", "novel", "novel"),
        ("aozora_heldout_manifest.json", None, "heldout"),
        ("aozora_heldout2_manifest.json", None, "heldout"),
    ):
        for e in json.loads((DATA / manifest).read_text(encoding="utf-8")):
            if genre is None or e["genre"] == genre:
                yield DATA / "aozora_cache" / f"{prefix}_{e['author_id']}_{e['work_id']}.txt"


@pytest.fixture
def require_aozora_cache():
    """Skip when the git-ignored Aozora text cache is incomplete (tests never download it)."""
    files = list(_required_cache_files())
    missing = sum(not p.is_file() for p in files)
    if missing:
        pytest.skip(
            f"Aozora cache incomplete: {missing}/{len(files)} files missing in data/aozora_cache/ "
            "(fetch the zip_url entries of data/aozora*_manifest.json)"
        )

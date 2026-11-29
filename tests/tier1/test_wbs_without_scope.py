"""A WBS file without the optional `scope_description` column is accepted and
its Work_Packages are matched on the normalized name alone.

Validates: Requirements 1.20, 17.21, 27.7
"""
import io

import numpy as np
import pytest

from src import io as fio
from src.matching import (item_embedding_text, match_with_embeddings,
                          package_embedding_text)
from src.models import CbsRow
from src.normalizer import normalize

pytestmark = pytest.mark.tier1

WBS_NO_SCOPE = (
    "project_id,wbs_code,wbs_name,budget,planned_start,planned_finish,percent_complete\n"
    "P01,1.1,Sold. de tuberia,1000.0,2026-01-01,2026-03-01,40.0\n"
    "P01,1.2,Mov. de tierras,2000.0,2026-02-01,2026-04-01,10.0\n"
)


def _parse():
    return fio.parse_wbs_file(io.StringIO(WBS_NO_SCOPE), "wbs.csv")


def test_file_without_scope_column_is_accepted_with_empty_scope():
    packages = _parse()
    assert [p.wbs_code for p in packages] == ["1.1", "1.2"]
    assert all(p.scope_description == "" for p in packages)


def test_embedding_text_is_the_normalized_name_alone():
    for p in _parse():
        text = package_embedding_text(p.wbs_name, p.scope_description)
        assert text == normalize(p.wbs_name)
    assert package_embedding_text("Sold. de tuberia", "") == "soldadura de tuberia"


def test_live_matcher_embeds_the_name_alone():
    packages = _parse()
    seen = []

    def embed(texts):
        seen.append(list(texts))
        return np.eye(len(texts), 4)

    item = CbsRow("P01", "1.1", "1.", "item", "Sold. de tuberia", "m", 1.0, 1.0, 1.0, id=1)
    records = match_with_embeddings([item], packages, embed)

    assert seen[0] == [normalize(p.wbs_name) for p in packages]
    assert seen[1] == [item_embedding_text(item.description)]
    assert len(records) == 1

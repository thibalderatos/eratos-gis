"""Tests — delivery datasets module."""

from eratos.datasets import GOLDEN_DATASET


def test_golden_dataset_shape():
    assert len(GOLDEN_DATASET) == 7
    for row in GOLDEN_DATASET:
        assert "id" in row and "metric" in row and "facts" in row and "expected" in row

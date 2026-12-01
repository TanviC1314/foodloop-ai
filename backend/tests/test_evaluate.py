import pandas as pd
import pytest

from app.ml.evaluate import paired_difference


def test_paired_difference_reports_mean_error_and_share_of_wins():
    candidate = pd.Series([1.0, 2.0, 3.0, 4.0])
    reference = pd.Series([2.0, 2.0, 5.0, 3.0])

    mean, error, share = paired_difference(candidate, reference)

    # Differences: -1, 0, -2, +1.
    assert mean == pytest.approx(-0.5)
    assert error == pytest.approx(pd.Series([-1, 0, -2, 1]).std(ddof=1) / 2)
    assert share == 0.5

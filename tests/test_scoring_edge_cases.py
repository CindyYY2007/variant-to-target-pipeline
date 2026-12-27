import pytest
from target_assessment.assessor import AssessorResult
from target_assessment.scoring import aggregate


@pytest.mark.parametrize(
    "score,confidence,expected",
    [
        (None, 1, "insufficient_evidence"),
        (0.7, 0, "insufficient_evidence"),
        (0.7, 1, "positive"),
        (0.69, 1, "negative"),
    ],
)
def test_boundaries(score, confidence, expected):
    r = AssessorResult("example", "gene", "positive", score, confidence)
    assert aggregate([("example", r, 1)], score_threshold=0.7)["verdict"] == expected

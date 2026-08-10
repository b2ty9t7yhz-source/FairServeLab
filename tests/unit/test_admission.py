import pytest

from fairservelab.admission import AdmissionDecision, BoundedAdmission


def test_bounded_admission_uses_queued_plus_running() -> None:
    admission = BoundedAdmission(capacity=3)

    assert admission.decide(queued=1, running=1) is AdmissionDecision.ADMIT
    assert admission.decide(queued=2, running=1) is AdmissionDecision.REJECT_CAPACITY


@pytest.mark.parametrize(("queued", "running"), [(-1, 0), (0, -1)])
def test_bounded_admission_rejects_negative_counts(queued: int, running: int) -> None:
    with pytest.raises(ValueError):
        BoundedAdmission(3).decide(queued=queued, running=running)

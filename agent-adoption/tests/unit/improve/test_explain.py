from agent_adoption.improve.explain import FIX_LABELS, describe_findings, no_fix_message
from agent_adoption.models.improve import FixType, InvarianceReport


def test_every_fix_type_has_a_name() -> None:
    assert set(FIX_LABELS) == set(FixType)


def test_findings_are_listed_by_kind() -> None:
    report = InvarianceReport(passed=False, added_numbers=("9,900",), hype=("역대급", "최저가"))
    assert (
        describe_findings(report) == "원본에 없는 숫자 9,900; 원본에 없는 과장 표현 역대급, 최저가"
    )


def test_no_skip_reasons_still_reads_as_a_sentence() -> None:
    assert no_fix_message(()) == "적용할 수 있는 수정이 없어 재측정하지 않았습니다."

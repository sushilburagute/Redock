from redock.openapi import CONTRACT, describe


def test_the_checked_in_contract_is_current() -> None:
    assert CONTRACT.read_text(encoding="utf-8") == describe(), (
        "Run `uv run python -m redock.openapi` and review the change."
    )

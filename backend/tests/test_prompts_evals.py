import pytest

from backend.prompts.service import (
    render_template,
    render_messages,
    variable_names,
)

from backend.evaluations.scoring import score_output


def test_template_variables():

    assert variable_names(
        "Hello {{name}}",
        "{{order_id}}",
    ) == ["name","order_id"]


def test_render_template():

    assert render_template(
        "Hello {{name}}",
        {"name":"Tomato"},
    ) == "Hello Tomato"


def test_missing_variable():

    with pytest.raises(ValueError):

        render_template(
            "{{name}}",
            {},
        )


def test_render_messages():

    messages = render_messages(
        {
            "system_prompt":"Classify refunds",
            "user_prompt":"Order: {{order}}",
        },
        {"order":"ORD-1001"},
    )

    assert messages[0]["role"] == "system"
    assert messages[1]["content"] == "Order: ORD-1001"


def test_exact_match_score():

    assert score_output(" APPROVE ", "approve") == 1.0
    assert score_output("DENY", "APPROVE") == 0.0


def test_json_score():

    assert score_output(
        '{"approved":true}',
        {"approved":True},
    ) == 1.0

    assert score_output(
        '{"approved":false}',
        {"approved":True},
    ) == 0.0
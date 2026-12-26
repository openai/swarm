import re

import pytest

from swarm import Agent, Swarm, create_triage_agent
from swarm.util import function_to_json
from tests.mock_client import MockOpenAIClient, create_mock_response


def tool_names(agent):
    return [function_to_json(f)["function"]["name"] for f in agent.functions]


@pytest.mark.parametrize(
    "agent_name, expected",
    [
        ("Sales Agent", "transfer_to_sales_agent"),
        ("Help-Desk_1", "transfer_to_help-desk_1"),
        ("Sales & Support", "transfer_to_sales_support"),
        ("東京", "transfer_to_agent"),
        ("", "transfer_to_agent"),
        ("a" * 100, "transfer_to_" + "a" * 52),
    ],
)
def test_transfer_names_are_valid_tool_names(agent_name, expected):
    triage = create_triage_agent("Triage", "Route", [Agent(name=agent_name)])

    assert tool_names(triage) == [expected]
    assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", expected)


@pytest.mark.parametrize(
    "first, second",
    [
        ("Sales Agent", "sales agent"),
        ("A/B", "A B"),
        ("a" * 60, "a" * 61),
    ],
)
def test_colliding_names_raise_and_leave_agents_unchanged(first, second):
    agents = [Agent(name=first), Agent(name=second)]

    with pytest.raises(ValueError, match="Rename one of them") as error:
        create_triage_agent("Triage", "Route", agents, add_backlinks=True)

    assert repr(first) in str(error.value)
    assert repr(second) in str(error.value)
    assert all(agent.functions == [] for agent in agents)


def test_triage_agent_hands_off_to_the_chosen_agent():
    sales, refunds = Agent(name="Sales & Support"), Agent(name="Refunds")
    triage = create_triage_agent("Triage", "Route", [sales, refunds])
    client = MockOpenAIClient()
    client.set_sequential_responses(
        [
            create_mock_response(
                message={"role": "assistant", "content": ""},
                function_calls=[{"name": "transfer_to_sales_support"}],
            ),
            create_mock_response({"role": "assistant", "content": "Hello"}),
        ]
    )

    response = Swarm(client=client).run(
        agent=triage, messages=[{"role": "user", "content": "Hi"}]
    )

    assert response.agent is sales


@pytest.mark.parametrize("add_backlinks", [True, False])
def test_backlinks(add_backlinks):
    def existing_tool():
        return "ok"

    agent = Agent(name="Sales", functions=[existing_tool])
    triage = create_triage_agent(
        "Triage", "Route", [agent], add_backlinks=add_backlinks
    )

    if add_backlinks:
        assert tool_names(agent) == ["existing_tool", "transfer_to_triage"]
        assert agent.functions[-1]() is triage
    else:
        assert tool_names(agent) == ["existing_tool"]

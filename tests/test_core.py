import pytest
from swarm import Swarm, Agent
from tests.mock_client import MockOpenAIClient, create_mock_response
from unittest.mock import Mock
import json

DEFAULT_RESPONSE_CONTENT = "sample response content"


@pytest.fixture
def mock_openai_client():
    m = MockOpenAIClient()
    m.set_response(
        create_mock_response({"role": "assistant", "content": DEFAULT_RESPONSE_CONTENT})
    )
    return m


def test_run_with_simple_message(mock_openai_client: MockOpenAIClient):
    agent = Agent()
    # set up client and run
    client = Swarm(client=mock_openai_client)
    messages = [{"role": "user", "content": "Hello, how are you?"}]
    response = client.run(agent=agent, messages=messages)

    # assert response content
    assert response.messages[-1]["role"] == "assistant"
    assert response.messages[-1]["content"] == DEFAULT_RESPONSE_CONTENT


def test_tool_call(mock_openai_client: MockOpenAIClient):
    expected_location = "San Francisco"

    # set up mock to record function calls
    get_weather_mock = Mock()

    def get_weather(location):
        get_weather_mock(location=location)
        return "It's sunny today."

    agent = Agent(name="Test Agent", functions=[get_weather])
    messages = [
        {"role": "user", "content": "What's the weather like in San Francisco?"}
    ]

    # set mock to return a response that triggers function call
    mock_openai_client.set_sequential_responses(
        [
            create_mock_response(
                message={"role": "assistant", "content": ""},
                function_calls=[
                    {"name": "get_weather", "args": {"location": expected_location}}
                ],
            ),
            create_mock_response(
                {"role": "assistant", "content": DEFAULT_RESPONSE_CONTENT}
            ),
        ]
    )

    # set up client and run
    client = Swarm(client=mock_openai_client)
    response = client.run(agent=agent, messages=messages)

    get_weather_mock.assert_called_once_with(location=expected_location)
    assert response.messages[-1]["role"] == "assistant"
    assert response.messages[-1]["content"] == DEFAULT_RESPONSE_CONTENT


def test_execute_tools_false(mock_openai_client: MockOpenAIClient):
    expected_location = "San Francisco"

    # set up mock to record function calls
    get_weather_mock = Mock()

    def get_weather(location):
        get_weather_mock(location=location)
        return "It's sunny today."

    agent = Agent(name="Test Agent", functions=[get_weather])
    messages = [
        {"role": "user", "content": "What's the weather like in San Francisco?"}
    ]

    # set mock to return a response that triggers function call
    mock_openai_client.set_sequential_responses(
        [
            create_mock_response(
                message={"role": "assistant", "content": ""},
                function_calls=[
                    {"name": "get_weather", "args": {"location": expected_location}}
                ],
            ),
            create_mock_response(
                {"role": "assistant", "content": DEFAULT_RESPONSE_CONTENT}
            ),
        ]
    )

    # set up client and run
    client = Swarm(client=mock_openai_client)
    response = client.run(agent=agent, messages=messages, execute_tools=False)
    print(response)

    # assert function not called
    get_weather_mock.assert_not_called()

    # assert tool call is present in last response
    tool_calls = response.messages[-1].get("tool_calls")
    assert tool_calls is not None and len(tool_calls) == 1
    tool_call = tool_calls[0]
    assert tool_call["function"]["name"] == "get_weather"
    assert json.loads(tool_call["function"]["arguments"]) == {
        "location": expected_location
    }


def test_handoff(mock_openai_client: MockOpenAIClient):
    def transfer_to_agent2():
        return agent2

    agent1 = Agent(name="Test Agent 1", functions=[transfer_to_agent2])
    agent2 = Agent(name="Test Agent 2")

    # set mock to return a response that triggers the handoff
    mock_openai_client.set_sequential_responses(
        [
            create_mock_response(
                message={"role": "assistant", "content": ""},
                function_calls=[{"name": "transfer_to_agent2"}],
            ),
            create_mock_response(
                {"role": "assistant", "content": DEFAULT_RESPONSE_CONTENT}
            ),
        ]
    )

    # set up client and run
    client = Swarm(client=mock_openai_client)
    messages = [{"role": "user", "content": "I want to talk to agent 2"}]
    response = client.run(agent=agent1, messages=messages)

    assert response.agent == agent2
    assert response.messages[-1]["role"] == "assistant"
    assert response.messages[-1]["content"] == DEFAULT_RESPONSE_CONTENT


def test_stream_merges_all_tool_calls_by_index(mock_openai_client):
    from openai.types.chat.chat_completion_chunk import ChoiceDelta

    def first(value):
        return f"first: {value}"

    def second(value):
        return f"second: {value}"

    def chunk(calls):
        choice = Mock(delta=ChoiceDelta(role="assistant", tool_calls=calls))
        return Mock(choices=[choice])

    mock_openai_client.chat.completions.create.return_value = [
        chunk([
            {"index": 1, "id": "b", "type": "function",
             "function": {"name": "second", "arguments": '{"value":'}},
            {"index": 0, "id": "a", "type": "function",
             "function": {"name": "first", "arguments": '{"value":'}},
        ]),
        chunk([
            {"index": 0, "function": {"arguments": "1}"}},
            {"index": 1, "function": {"arguments": "2}"}},
        ]),
    ]
    client = Swarm(client=mock_openai_client)
    stream = client.run(
        agent=Agent(functions=[first, second]),
        messages=[],
        stream=True,
        max_turns=1,
    )
    events = list(stream)
    assert [call["index"] for call in events[1]["tool_calls"]] == [1, 0]
    messages = events[-1]["response"].messages
    assert [call["id"] for call in messages[0]["tool_calls"]] == ["a", "b"]
    assert [(m["tool_call_id"], m["content"]) for m in messages[1:]] == [
        ("a", "first: 1"),
        ("b", "second: 2"),
    ]


@pytest.mark.parametrize("grouped", [True, False], ids=["same", "split"])
def test_stream_next_request_tool_order(mock_openai_client, grouped):
    from openai.types.chat.chat_completion_chunk import ChoiceDelta

    def echo(value):
        return value

    def chunk(**kwargs):
        delta = ChoiceDelta(role="assistant", **kwargs)
        return Mock(choices=[Mock(delta=delta)])

    calls = [
        {
            "index": index,
            "id": call_id,
            "type": "function",
            "function": {"name": "echo", "arguments": json.dumps({"value": value})},
        }
        for index, call_id, value in [(1, "b", "second"), (0, "a", "first")]
    ]
    groups = [calls] if grouped else [[call] for call in calls]
    mock_openai_client.set_sequential_responses([
        [chunk(tool_calls=group) for group in groups],
        [chunk(content="Done")],
    ])

    client = Swarm(client=mock_openai_client)
    list(client.run(agent=Agent(functions=[echo]), messages=[], stream=True))

    requests = mock_openai_client.chat.completions.create.call_args_list
    assert len(requests) == 2
    messages = requests[1].kwargs["messages"]
    roles = [m["role"] for m in messages]
    assert roles == ["system", "assistant", "tool", "tool"]
    assert [call["id"] for call in messages[1]["tool_calls"]] == ["a", "b"]
    assert [(m["tool_call_id"], m["content"]) for m in messages[2:]] == [
        ("a", "first"),
        ("b", "second"),
    ]

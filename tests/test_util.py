from swarm.util import function_to_json


def test_basic_function():
    def basic_function(arg1, arg2):
        return arg1 + arg2

    result = function_to_json(basic_function)
    assert result == {
        "type": "function",
        "function": {
            "name": "basic_function",
            "description": "",
            "parameters": {
                "type": "object",
                "properties": {
                    "arg1": {"type": "string"},
                    "arg2": {"type": "string"},
                },
                "required": ["arg1", "arg2"],
            },
        },
    }


def test_complex_function():
    def complex_function_with_types_and_descriptions(
        arg1: int, arg2: str, arg3: float = 3.14, arg4: bool = False
    ):
        """This is a complex function with a docstring."""
        pass

    result = function_to_json(complex_function_with_types_and_descriptions)
    assert result == {
        "type": "function",
        "function": {
            "name": "complex_function_with_types_and_descriptions",
            "description": "This is a complex function with a docstring.",
            "parameters": {
                "type": "object",
                "properties": {
                    "arg1": {"type": "integer"},
                    "arg2": {"type": "string"},
                    "arg3": {"type": "number"},
                    "arg4": {"type": "boolean"},
                },
                "required": ["arg1", "arg2"],
            },
        },
    }


def test_builtin_collection_annotations():
    def collect_items(values: list, mapping: dict):
        return values, mapping

    result = function_to_json(collect_items)
    properties = result["function"]["parameters"]["properties"]
    assert properties["values"] == {"type": "array"}
    assert properties["mapping"] == {"type": "object"}


def test_generic_collection_annotations():
    from typing import Dict, List, Set, Tuple

    def collect_items(
        values: List[str],
        mapping: Dict[str, int],
        tags: list[str],
        coords: Tuple[int, int],
        unique: Set[str],
    ):
        return values, mapping, tags, coords, unique

    result = function_to_json(collect_items)
    properties = result["function"]["parameters"]["properties"]
    assert properties["values"] == {"type": "array"}
    assert properties["mapping"] == {"type": "object"}
    assert properties["tags"] == {"type": "array"}
    assert properties["coords"] == {"type": "array"}
    assert properties["unique"] == {"type": "array"}


def test_unknown_annotation_raises_keyerror():
    import pytest

    class Payload:
        pass

    def handle_payload(payload: Payload):
        return payload

    with pytest.raises(KeyError, match="Unknown type annotation"):
        function_to_json(handle_payload)


def test_any_annotation():
    from typing import Any

    def process(payload: Any):
        pass

    result = function_to_json(process)
    assert result["function"]["parameters"]["properties"]["payload"] == {"type": "string"}


def test_optional_and_union_annotations():
    from typing import List, Literal, Optional, Union

    def fetch(
        city: str,
        unit: Optional[str] = None,
        limit: Optional[int] = None,
        tags: Optional[List[str]] = None,
        mixed: Union[int, str] = 1,
        modern: str | None = None,
        mode: Literal["a", "b"] = "a",
    ):
        pass

    result = function_to_json(fetch)
    properties = result["function"]["parameters"]["properties"]
    assert properties["city"] == {"type": "string"}
    assert properties["unit"] == {"type": "string"}
    assert properties["limit"] == {"type": "integer"}
    assert properties["tags"] == {"type": "array"}
    assert properties["mixed"] == {"type": "string"}
    assert properties["modern"] == {"type": "string"}
    assert properties["mode"] == {"type": "string"}


def test_none_annotation():
    def reset(val: None):
        pass

    result = function_to_json(reset)
    properties = result["function"]["parameters"]["properties"]
    assert properties["val"] == {"type": "null"}

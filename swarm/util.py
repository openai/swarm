import inspect
import types
from datetime import datetime
from typing import Any, Literal, Union, get_args, get_origin


def debug_print(debug: bool, *args: str) -> None:
    if not debug:
        return
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    message = " ".join(map(str, args))
    print(f"\033[97m[\033[90m{timestamp}\033[97m]\033[90m {message}\033[0m")


def merge_fields(target, source):
    for key, value in source.items():
        if isinstance(value, str):
            target[key] += value
        elif value is not None and isinstance(value, dict):
            merge_fields(target[key], value)


def merge_chunk(final_response: dict, delta: dict) -> None:
    delta.pop("role", None)
    merge_fields(final_response, delta)

    tool_calls = delta.get("tool_calls")
    if tool_calls and len(tool_calls) > 0:
        index = tool_calls[0].pop("index")
        merge_fields(final_response["tool_calls"][index], tool_calls[0])


def function_to_json(func) -> dict:
    """
    Converts a Python function into a JSON-serializable dictionary
    that describes the function's signature, including its name,
    description, and parameters.

    Args:
        func: The function to be converted.

    Returns:
        A dictionary representing the function's signature in JSON format.
    """
    type_map = {
        str: "string",
        int: "integer",
        float: "number",
        bool: "boolean",
        list: "array",
        dict: "object",
        type(None): "null",
        None: "null",
        set: "array",
        tuple: "array",
        frozenset: "array",
        Any: "string",
    }

    def json_type_for_annotation(annotation, param_name: str) -> str:
        if annotation is inspect.Parameter.empty:
            return "string"

        origin = get_origin(annotation)

        if origin in (Union, types.UnionType):
            members = [
                a for a in get_args(annotation)
                if a not in (type(None), None)
            ]
            if len(members) == 1:
                return json_type_for_annotation(members[0], param_name)
            return "string"

        if origin is Literal:
            return "string"

        mapped_type = origin or annotation
        try:
            return type_map[mapped_type]
        except KeyError as e:
            raise KeyError(
                f"Unknown type annotation {annotation} for parameter {param_name}: {str(e)}"
            ) from None

    try:
        signature = inspect.signature(func)
    except ValueError as e:
        raise ValueError(
            f"Failed to get signature for function {func.__name__}: {str(e)}"
        )

    parameters = {}
    for param in signature.parameters.values():
        parameters[param.name] = {
            "type": json_type_for_annotation(param.annotation, param.name)
        }

    required = [
        param.name
        for param in signature.parameters.values()
        if param.default == inspect._empty
    ]

    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": func.__doc__ or "",
            "parameters": {
                "type": "object",
                "properties": parameters,
                "required": required,
            },
        },
    }

# Standard library imports
import re
from typing import List, Union, Callable

# Local imports
from .types import Agent

# The API rejects tool names longer than this
MAX_TOOL_NAME_LENGTH = 64


def _transfer_tool_name(agent_name: str) -> str:
    """Converts an agent name into a valid tool name, e.g. transfer_to_sales_agent."""
    slug = re.sub(r"[^a-z0-9_-]+", "_", agent_name.lower()).strip("_") or "agent"
    return f"transfer_to_{slug}"[:MAX_TOOL_NAME_LENGTH]


def create_triage_agent(
    name: str,
    instructions: Union[str, Callable[[], str]],
    agents: List[Agent],
    add_backlinks: bool = False,
) -> Agent:
    """
    Creates a triage agent that can route conversations to multiple sub-agents.

    This helper function dynamically generates transfer functions for each provided
    agent and optionally adds backlink functions to route back to the triage agent.

    Args:
        name: The name of the triage agent.
        instructions: Instructions for the triage agent (string or callable).
        agents: List of agents that the triage agent can transfer to.
        add_backlinks: If True, adds a transfer function to each sub-agent
                       to route back to the triage agent.

    Returns:
        A configured Agent with transfer functions for all sub-agents.

    Raises:
        ValueError: If two agents map to the same transfer function name.

    Example:
        >>> sales_agent = Agent(name="Sales Agent", instructions="Handle sales")
        >>> refunds_agent = Agent(name="Refunds Agent", instructions="Handle refunds")
        >>> triage = create_triage_agent(
        ...     name="Triage Agent",
        ...     instructions="Route users to the right agent",
        ...     agents=[sales_agent, refunds_agent],
        ...     add_backlinks=True
        ... )
    """
    transfer_functions = []

    def create_transfer_function(agent: Agent, tool_name: str) -> Callable:
        """Creates a transfer function for the given agent."""

        def transfer_func():
            """Transfer to {agent_name}."""
            return agent

        # Set function name and docstring dynamically
        transfer_func.__name__ = tool_name
        transfer_func.__doc__ = f"Transfer the conversation to the {agent.name}."
        return transfer_func

    # Create transfer functions for all sub-agents
    # Swarm looks functions up by name, so a duplicate would route to the wrong agent
    used_names = {}
    for agent in agents:
        tool_name = _transfer_tool_name(agent.name)
        if tool_name in used_names:
            raise ValueError(
                f"Agents {used_names[tool_name]!r} and {agent.name!r} both map to "
                f"the transfer function {tool_name!r}. Rename one of them."
            )
        used_names[tool_name] = agent.name
        transfer_functions.append(create_transfer_function(agent, tool_name))

    # Create the triage agent
    triage_agent = Agent(
        name=name,
        instructions=instructions,
        functions=transfer_functions,
    )

    # Add backlinks if requested
    if add_backlinks:

        def transfer_to_triage():
            """Transfer back to the triage agent."""
            return triage_agent

        # Add the backlink function to each sub-agent
        for agent in agents:
            # Create a new list to avoid mutating the original
            agent.functions = list(agent.functions) + [transfer_to_triage]

    return triage_agent

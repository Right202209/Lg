from langchain.messages import ToolMessage

from .tool import tools_by_name


def tool_node(state: dict) -> dict:
    tool_messages = []
    for tool_call in state["messages"][-1].tool_calls:
        tool_name = tool_call["name"]
        try:
            tool = tools_by_name[tool_name]
        except KeyError as exc:
            raise ValueError(f"Unknown tool requested: {tool_name}") from exc

        observation = tool.invoke(tool_call["args"])
        tool_messages.append(
            ToolMessage(content=str(observation), tool_call_id=tool_call["id"])
        )
    return {"messages": tool_messages}

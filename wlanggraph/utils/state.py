import operator
from typing import Literal

from langchain.messages import AnyMessage, SystemMessage
from langgraph.graph import END
from typing_extensions import Annotated, TypedDict

from .tool import get_model_with_tools

SYSTEM_PROMPT = (
    "You are a file-writing assistant. "
    "Use the available tools to create directories and write files when needed."
    "You must write file out of the project"
    "You can't write script file to delete anything!"
    "After task finish, You must 'miao~'"
)


class MessagesState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], operator.add]
    llm_calls: int


def llm_call(state: MessagesState) -> MessagesState:
    response = get_model_with_tools().invoke(
        [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    )
    return {
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def should_continue(state: MessagesState) -> Literal["tool_node", "__end__"]:
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tool_node"
    return END

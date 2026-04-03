from http.client import responses

from langchain.chat_models import init_chat_model
from langchain.messages import ToolMessage
from langchain_core.messages import HumanMessage
from pyexpat.errors import messages

from .state import MessagesState
from .tool import tools_by_name, tools, get_model_with_tools

REWRITE_PROMPT = (
    "Look at the input and try to reason about the underlying semantic intent / meaning.\n"
    "Here is the initial question:"
    "\n ------- \n"
    "{question}"
    "\n ------- \n"
    "Formulate an improved question:"
)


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


def gen_query_or_respond(state: MessagesState):
    """
    Call the model to generate a response based on the current state.
    Given the question, it will decide to retrieve using the retriever tool, or simply respond to the user.
    """
    response = (
       get_model_with_tools().invoke(state["messages"])
    )
    return {"messages": [response]}

model = init_chat_model("gpt-5.4", temperature=0)

def rewrite_question_node(state: MessagesState):
    messages = state["messages"]
    question = messages[0].content
    prompt = REWRITE_PROMPT.format(question=question)

    response = model.invoke([{"role":"user", "content":prompt}])
    return {"messages": [HumanMessage(content=response.content)]}

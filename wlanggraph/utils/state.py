import operator
from typing import Literal

from langchain.chat_models import init_chat_model
from langchain.messages import AnyMessage, SystemMessage
from langgraph.graph import END
from pydantic import BaseModel, Field
from typing_extensions import Annotated, TypedDict

from .tool import get_model_with_tools

SYSTEM_PROMPT = (
    "You are a file-writing assistant. speak Chinese"
    "Use the available tools to create directories and write files when needed. "
    # 明确约束模型: 聊天里只要出现 URL，就优先调用网页解析工具。
    "If the user message contains one or more http/https URLs, call parse_urls_from_message with the full user message before answering. "
    "If the user only sends a URL, treat it as a request to summarize the page. "
    "You must write file out of the project. "
    "You can't write script file to delete anything! "
    "After task finish, You must 'miao~', and output random cat emoji"
)


class MessagesState(TypedDict, total=False):
    # messages 使用 operator.add 作为 reducer，节点返回的新消息会自动追加到历史里。
    messages: Annotated[list[AnyMessage], operator.add]
    llm_calls: int


GRADE_PROMPT = (
    "You are a grader assessing relevance of a retrieved document to a user question. \n "
    "Here is the retrieved document: \n\n {context} \n\n"
    "Here is the user question: {question} \n"
    "If the document contains keyword(s) or semantic meaning related to the user question, grade it as relevant. \n"
    "Give a binary score 'yes' or 'no' score to indicate whether the document is relevant to the question."
)


class GradeDocument(BaseModel):
    """
    Grade documents using a binary score for relevance check.
    """

    binary_score: str = Field(
        desription="Relevance score: 'yes' if relevant, or 'no' if not relevant"
    )


def llm_call(state: MessagesState) -> MessagesState:
    # 模型已通过 bind_tools 绑定工具，这里只负责把系统提示和消息历史一起送入模型。
    response = get_model_with_tools().invoke(
        [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    )
    return {
        "messages": [response],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def should_continue(state: MessagesState) -> Literal["tool_node", "__end__"]:
    # 条件路由: 如果模型返回了 tool_calls，就进入工具节点；否则结束当前回合。
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tool_node"
    return END


grader_model = init_chat_model("gpt-5.2", temperature=0)


def grade_document(state: MessagesState) -> Literal["generate_answer", "rewrite_question"]:
    """
    Determine whether the retrieved documents are relevant to the question.
    """

    quetion = state["messages"][0].content
    context = state["messages"][-1].content

    prompt = GRADE_PROMPT.format(question=quetion, context=context)
    response = grader_model.with_structured_output(GradeDocument).invoke(
        [{"role": "user", "content": prompt}]
    )
    score = response.binary_score
    if score == "yes":
        return "generate_answer"
    if score == "no":
        return "rewrite_question"

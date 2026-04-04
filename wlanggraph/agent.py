from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langchain_core.runnables import RunnableConfig

try:
    from .persistence import create_checkpointer
    from .utils.nodes import tool_node
    from .utils.state import MessagesState, llm_call, should_continue
except ImportError:
    from persistence import create_checkpointer
    from utils.nodes import tool_node
    from utils.state import MessagesState, llm_call, should_continue


def build_agent(checkpointer: BaseCheckpointSaver | None = None):
    if checkpointer is None:
        checkpointer = create_checkpointer()

    # LangGraph 的基本闭环:
    # START -> llm_call -> (tool_node 或 END)
    # 只要模型还在发起 tool_calls，就会在 llm_call 和 tool_node 之间循环。
    agent_builder = StateGraph(MessagesState)
    agent_builder.add_node("llm_call", llm_call)
    agent_builder.add_node("tool_node", tool_node)
    agent_builder.add_edge(START, "llm_call")
    agent_builder.add_conditional_edges(
        "llm_call",
        should_continue,
        ["tool_node", END],
    )
    agent_builder.add_edge("tool_node", "llm_call")
    return agent_builder.compile(checkpointer=checkpointer)


agent = build_agent()

config: RunnableConfig = {"configurable": {"thread_id": "1"}}

if __name__ == "__main__":
    from langchain.messages import HumanMessage

    messages = [HumanMessage(content="Create a tests folder and write 2 hello.txt.")]

    # invoke 会等到整轮执行结束后再返回完整结果。
    # result = agent.invoke({"messages": messages})
    # for message in result["messages"]:
    #     message.pretty_print()

    # stream 会逐步吐出节点更新，便于观察 LangGraph 的执行过程。
    for chunk in agent.stream(
        {"messages": messages},
        config,
        stream_mode=["updates", "custom"],
        version="v2",
    ):
        for node_name, node_delta in chunk.items():
            if "messages" in node_delta:
                # 消息对象用 pretty_print 展示，可读性更好。
                for message in node_delta["messages"]:
                    message.pretty_print()
            else:
                print(f"Node '{node_name}' update: {node_delta}")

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

    # 等待完整结果返回后 循环打印消息
    # result = agent.invoke({"messages": messages})
    # for message in result["messages"]:
    #     message.pretty_print()

    # 同步流式：实时打印每个步骤的更新
    for chunk in agent.stream(
        {"messages": messages},
        config,
        stream_mode=["updates","custom"],
        version="v2"
    ):
        for node_name, node_delta in chunk.items():
            if "messages" in node_delta:
                # 打印新消息（支持 pretty_print）
                for message in node_delta["messages"]:
                    message.pretty_print()
            else:
                print(f"Node '{node_name}' update: {node_delta}")

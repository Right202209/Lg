__all__ = ["agent", "build_agent"]


def __getattr__(name: str):
    if name == "agent":
        from .agent import agent

        return agent
    if name == "build_agent":
        from .agent import build_agent

        return build_agent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

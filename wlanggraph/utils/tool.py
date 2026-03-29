import os
from functools import lru_cache
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain.tools import tool

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _load_local_env() -> None:
    if not ENV_FILE.exists():
        return

    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        name, value = stripped.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


_load_local_env()


@tool
def make_directory(path: str) -> str:
    """Create a directory if it does not already exist."""
    Path(path).mkdir(parents=True, exist_ok=True)
    return f"Created directory: {path}"


@tool
def write_file(directory: str, filename: str, content: str) -> str:
    """Create or overwrite a file with the provided content."""
    file_path = Path(directory) / filename
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return f"Wrote file: {file_path}"


tools = [make_directory, write_file]

tools_by_name = {tool_.name: tool_ for tool_ in tools}


@lru_cache(maxsize=1)
def get_model_with_tools():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            f"OPENAI_API_KEY is not set. Add it to {ENV_FILE} or export it in your shell."
        )

    model_name = os.getenv("OPENAI_MODEL", "gpt-5.4")
    model = init_chat_model(
        model_name,
        temperature=0.4,
    )
    return model.bind_tools(tools)

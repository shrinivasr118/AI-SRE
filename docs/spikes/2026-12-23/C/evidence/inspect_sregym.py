from pathlib import Path

root = Path("/home/fantasticfour/sregym-spike/SREGym")

def search_file(rel: str, terms: list[str]):
    p = root / rel
    if not p.exists():
        print(f"MISSING: {rel}")
        return
    print(f"\n=== {rel} ===")
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if any(t in line for t in terms):
            print(f"{i:4d}: {line}")

search_file(
    "main.py",
    [
        "--seed",
        "--judge",
        "--agent",
        "--suite",
        "--n-attempts",
        "AGENT_API_BASE",
        "container_isolation",
        "results",
        "sregym-lite",
    ],
)
search_file(
    "llm_backend/get_llm_backend.py",
    ["def ", "api_base", "AGENT_API_BASE", "OLLAMA", "litellm"],
)
search_file(
    "llm_backend/judge_bridge.py",
    ["def ", "judge", "api_base", "AGENT_API_BASE", "litellm"],
)
search_file(
    "mcp_server/sregym_mcp_server.py",
    ["def ", "tool", "prometheus", "jaeger", "loki", "kubectl", "submit"],
)
search_file("sregym/conductor/problems/registry.py", ["sregym-lite", "LITE", "def "])

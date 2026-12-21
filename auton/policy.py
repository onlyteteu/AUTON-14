ALLOWED_TOOLS = {"create_simulated_opportunity", "draft_internal_brief", "evaluate_brief"}


class PolicyDenied(Exception):
    pass


def require_tool(name):
    if name not in ALLOWED_TOOLS:
        raise PolicyDenied(f"Ferramenta bloqueada: {name}")
    return name

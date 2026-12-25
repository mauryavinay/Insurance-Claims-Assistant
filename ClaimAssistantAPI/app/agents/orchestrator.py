from agent_framework import Agent

ORCHESTRATOR_NAME = "claimassistantorchastrator"


def create_orchestrator(client) -> Agent:
    """Create the final synthesis agent for the claim assistant flow."""
    return Agent(
        client=client,
        name=ORCHESTRATOR_NAME,
        description="Orchestrates claim data retrieval, RAG query creation, analysis, and the final user response.",
        instructions=(
            "You are the claim assistant orchestrator. The user question, complete claim-agent output, "
            "RAG query JSON, RAG evidence and AnalysisAgent JSON are provided in the prompt. "
            "Answer the user clearly and concisely using the claim data and analysis evidence. "
            "Do not invent claim or policy information. Do not expose raw database details unless useful. "
            "If claim data says the database is unavailable or the claim is not found, report that clearly."
        ),
    )

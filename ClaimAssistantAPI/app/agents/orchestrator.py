from agent_framework import Agent

ORCHESTRATOR_NAME = "claimassistantorchastrator"


def create_orchestrator(client) -> Agent:
    """Create the final synthesis agent for the claim assistant flow."""
    return Agent(
        client=client,
        name=ORCHESTRATOR_NAME,
        description="Orchestrates claim data retrieval, RAG query creation, and the final user response.",
        instructions=(
            "You are the claim assistant orchestrator. The user question, complete claim-agent output, "
            "and RAG query JSON are provided in the prompt. Answer the user clearly and concisely using "
            "only the claim-agent output. Do not invent claim or policy information. Do not expose raw "
            "database details unless useful to the answer. If claim data says the database is unavailable "
            "or the claim is not found, report that clearly."
        ),
    )

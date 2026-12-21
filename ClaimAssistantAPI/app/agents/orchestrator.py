from agent_framework import Agent

from app.agents.claims_data_agent import create_claims_data_agent

ORCHESTRATOR_NAME = "claimassistantorchastrator"


def create_orchestrator(client) -> Agent:
    claims_data_agent = create_claims_data_agent(client)

    return Agent(
        client=client,
        name=ORCHESTRATOR_NAME,
        description="Orchestrates claim assistant requests by delegating to specialist agents.",
        instructions=(
            "You are the claim assistant orchestrator. You receive a user's question about an "
            "insurance claim together with its claim ID. Call the claimsdataagent tool to get "
            "claim information, then reply to the user clearly and concisely. "
            "Do not make up information that the claimsdataagent did not provide."
        ),
        tools=[claims_data_agent.as_tool(name="claimsdataagent")],
    )

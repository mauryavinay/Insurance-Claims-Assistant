from agent_framework import Agent

from app.tools.claims_tools import get_claim_details


def create_claims_data_agent(client) -> Agent:
    return Agent(
        client=client,
        name="claimsdataagent",
        description="Retrieves and explains insurance claim data (status, amounts, dates, adjuster, notes) for a given claim ID.",
        instructions=(
            "You are the claims data agent. Use the get_claim_details tool to look up the claim "
            "and answer only from the data it returns. If the claim is not found, say so. "
            "Never invent claim data."
        ),
        tools=[get_claim_details],
    )

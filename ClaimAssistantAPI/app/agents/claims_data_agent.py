from agent_framework import Agent

from app.tools.claims_tools import get_claim_details


def create_claims_data_agent(client) -> Agent:
    return Agent(
        client=client,
        name="claimsdataagent",
        description="Retrieves complete claim, customer, policy, medical-history, document, and hospital data from Azure SQL.",
        instructions=(
            "You are the claims data agent. The user provides a claim ID. Use the "
            "get_claim_details tool to retrieve the complete ClaimEvents record for that claim. "
            "The tool also retrieves the related customer, policy, medical-history, claim-document, "
            "and hospital records using the CustomerId, PolicyNumber, and HospitalId from the claim. "
            "Answer only from the returned database data. If claimFound is null and databaseError is present, "
            "say that the claim database is unavailable; do not say that the claim was not found. "
            "If claimFound is false, clearly say that no claim was found. Never infer or invent missing values."
        ),
        tools=[get_claim_details],
    )

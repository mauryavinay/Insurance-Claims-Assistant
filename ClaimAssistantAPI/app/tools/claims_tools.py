from typing import Annotated

from agent_framework import tool
from pydantic import Field

# Placeholder data source. Replace with a real claims system / database call.
_CLAIMS: dict[str, dict] = {
    "CLM-1001": {
        "status": "Under Review",
        "type": "Auto",
        "amount_claimed": 4500.00,
        "date_of_loss": "2026-11-02",
        "adjuster": "Priya Sharma",
        "notes": "Awaiting repair estimate from the body shop.",
    },
    "CLM-1002": {
        "status": "Approved",
        "type": "Home",
        "amount_claimed": 12000.00,
        "date_of_loss": "2026-10-15",
        "adjuster": "John Miller",
        "notes": "Payment scheduled within 5 business days.",
    },
}


@tool(
    name="get_claim_details",
    description="Retrieve the details of an insurance claim by its claim ID.",
    approval_mode="never_require",
)
def get_claim_details(
    claim_id: Annotated[str, Field(description="The claim ID, for example CLM-1001.")],
) -> str:
    claim = _CLAIMS.get(claim_id.strip().upper())
    if claim is None:
        return f"No claim found with ID {claim_id}."
    lines = [f"Claim {claim_id.strip().upper()}:"]
    lines += [f"- {key}: {value}" for key, value in claim.items()]
    return "\n".join(lines)

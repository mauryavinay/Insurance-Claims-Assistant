import json
from typing import Annotated

from agent_framework import tool
from pydantic import Field

from app.dbaccess import (
    DatabaseConfigError,
    DatabaseError,
    get_claim,
    get_claim_documents,
    get_customer,
    get_hospital,
    get_medical_history,
    get_policy,
)


def get_claim_data(claim_id: str) -> dict:
    """Fetch complete claim database data as a dictionary."""
    normalized_claim_id = claim_id.strip()

    try:
        claim = get_claim(normalized_claim_id)
    except (DatabaseConfigError, DatabaseError) as exc:
        return {
            "claimFound": None,
            "claimId": normalized_claim_id,
            "databaseError": str(exc),
            "message": "The claim database is currently unavailable.",
        }

    if claim is None:
        return {
            "claimFound": False,
            "claimId": normalized_claim_id,
            "message": "No claim found.",
        }

    result: dict = {
        "claimFound": True,
        "claimId": normalized_claim_id,
        "claimEvents": claim,
    }

    customer_id = claim.get("CustomerId")
    policy_number = claim.get("PolicyNumber")
    hospital_id = claim.get("HospitalId")

    result["customer"] = get_customer(customer_id) if customer_id is not None else None
    result["policy"] = get_policy(policy_number) if policy_number is not None else None
    result["medicalHistory"] = get_medical_history(customer_id) if customer_id is not None else []
    result["claimDocuments"] = get_claim_documents(normalized_claim_id)
    result["hospital"] = get_hospital(hospital_id) if hospital_id is not None else None

    return result


@tool(
    name="get_claim_details",
    description="Retrieve the complete claim record and all related customer, policy, medical-history, document, and hospital data for a claim ID.",
    approval_mode="never_require",
)
def get_claim_details(
    claim_id: Annotated[str, Field(description="The exact claim ID from the user's request.")],
) -> str:
    """Fetch a claim and all related records using the database access functions."""
    return json.dumps(get_claim_data(claim_id), ensure_ascii=False, indent=2)

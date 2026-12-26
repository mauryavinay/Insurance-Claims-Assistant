import json
import time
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

DB_RETRY_DELAY_SECONDS = 5
DB_MAX_RETRIES = 2


def _fetch_claim_data_once(normalized_claim_id: str) -> dict:
    """Fetch a claim and all related database records once."""
    claim = get_claim(normalized_claim_id)
    if claim is None:
        return {
            "claimFound": False,
            "claimId": normalized_claim_id,
            "message": "No claim found.",
        }

    customer_id = claim.get("CustomerId")
    policy_number = claim.get("PolicyNumber")
    hospital_id = claim.get("HospitalId")

    return {
        "claimFound": True,
        "claimId": normalized_claim_id,
        "claimEvents": claim,
        "customer": get_customer(customer_id) if customer_id is not None else None,
        "policy": get_policy(policy_number) if policy_number is not None else None,
        "medicalHistory": get_medical_history(customer_id) if customer_id is not None else [],
        "claimDocuments": get_claim_documents(normalized_claim_id),
        "hospital": get_hospital(hospital_id) if hospital_id is not None else None,
    }


def get_claim_data(claim_id: str) -> dict:
    """Fetch complete claim data, retrying database outages 5 seconds apart."""
    normalized_claim_id = claim_id.strip()
    last_error: DatabaseConfigError | DatabaseError | None = None

    for attempt in range(DB_MAX_RETRIES + 1):
        try:
            result = _fetch_claim_data_once(normalized_claim_id)
            result["dbLookupAttempts"] = attempt + 1
            result["dbRetries"] = attempt
            return result
        except (DatabaseConfigError, DatabaseError) as exc:
            last_error = exc
            if attempt < DB_MAX_RETRIES:
                time.sleep(DB_RETRY_DELAY_SECONDS)

    return {
        "claimFound": None,
        "claimId": normalized_claim_id,
        "databaseError": str(last_error),
        "message": "The claim database is currently unavailable.",
        "dbLookupAttempts": DB_MAX_RETRIES + 1,
        "dbRetries": DB_MAX_RETRIES,
    }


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

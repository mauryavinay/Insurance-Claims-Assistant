"""Data-access functions for the insureclaims Azure SQL Database (pyodbc).

Configuration is read from the environment variable:
    DB_CONNECTION_STRING - full ODBC connection string
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterator, Sequence

import pyodbc

logger = logging.getLogger(__name__)

CONNECTION_STRING_ENV = "DB_CONNECTION_STRING"

Row = dict[str, Any]
Id = str | int


class DatabaseConfigError(RuntimeError):
    """Raised when required database configuration is missing."""


class DatabaseError(RuntimeError):
    """Raised when a database operation fails."""


def _get_connection_string() -> str:
    """Read the ODBC connection string from the environment."""
    value = os.environ.get(CONNECTION_STRING_ENV)
    if not value:
        raise DatabaseConfigError(f"Environment variable {CONNECTION_STRING_ENV} is not set.")
    return value


@contextmanager
def get_connection() -> Iterator[pyodbc.Connection]:
    """Open a connection and always close it when the block exits."""
    try:
        conn = pyodbc.connect(_get_connection_string())
    except pyodbc.Error as exc:
        logger.error("Failed to connect to Azure SQL: %s", exc)
        raise DatabaseError("Could not connect to the database.") from exc
    try:
        yield conn
    finally:
        conn.close()


def _to_json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _row_to_dict(cursor: pyodbc.Cursor, row: pyodbc.Row) -> Row:
    columns = [col[0] for col in cursor.description]
    return {name: _to_json_value(value) for name, value in zip(columns, row)}


def _query(sql: str, params: Sequence[Any], *, many: bool) -> list[Row]:
    """Run a parameterized query and return rows as dicts."""
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, params)
                if many:
                    rows = cursor.fetchall()
                else:
                    first = cursor.fetchone()
                    rows = [] if first is None else [first]
                return [_row_to_dict(cursor, r) for r in rows]
            finally:
                cursor.close()
    except pyodbc.Error as exc:
        logger.error("Query failed: %s", exc)
        raise DatabaseError("Database query failed.") from exc


def _fetch_one(sql: str, params: Sequence[Any]) -> Row | None:
    rows = _query(sql, params, many=False)
    return rows[0] if rows else None


def _fetch_all(sql: str, params: Sequence[Any]) -> list[Row]:
    return _query(sql, params, many=True)


def get_customer(customer_id: Id) -> Row | None:
    """Return the Customers row for customer_id, or None if not found."""
    return _fetch_one(
        "SELECT CustomerId, Name, Age, Gender, City, Occupation, AnnualIncome "
        "FROM Customers WHERE CustomerId = ?",
        (customer_id,),
    )


def get_policy(policy_number: Id) -> Row | None:
    """Return the Policies row for policy_number, or None if not found."""
    return _fetch_one(
        "SELECT PolicyNumber, CustomerId, PlanName, PolicyStartDate, Renewals, "
        "SumInsured, NoClaimBonus FROM Policies WHERE PolicyNumber = ?",
        (policy_number,),
    )


def get_medical_history(customer_id: Id) -> list[Row]:
    """Return all MedicalHistory rows for customer_id (empty list if none)."""
    return _fetch_all(
        "SELECT HistoryId, CustomerId, Diabetes, Hypertension, HeartDisease, Asthma, "
        "Smoking, Alcohol, BMI, PreExistingDisease, DiseaseDetails "
        "FROM MedicalHistory WHERE CustomerId = ?",
        (customer_id,),
    )


def get_claim(claim_id: Id) -> Row | None:
    """Return the ClaimEvents row for claim_id, or None if not found."""
    return _fetch_one(
        "SELECT ClaimId, CustomerId, PolicyNumber, HospitalId, Diagnosis, Symptoms, "
        "Severity, EmergencyFlag, AccidentRelated, PregnancyRelated, MentalHealthRelated, "
        "DiagnosisDate, AdmissionDate, DischargeDate, HospitalizationDays, ICUDays, "
        "EstimatedTreatmentCost, ClaimAmountRequested, PreviousClaimsCount, "
        "PreviousClaimAmount FROM ClaimEvents WHERE ClaimId = ?",
        (claim_id,),
    )


def get_claim_documents(claim_id: Id) -> Row | None:
    """Return the ClaimDocuments row for claim_id, or None if not found."""
    return _fetch_one(
        "SELECT DocumentId, ClaimId, DoctorPrescription, DiagnosticReports, "
        "DischargeSummary, HospitalBills, IdentityProof, AllDocumentsSubmitted "
        "FROM ClaimDocuments WHERE ClaimId = ?",
        (claim_id,),
    )


def get_hospital(hospital_id: Id) -> Row | None:
    """Return the Hospitals row for hospital_id, or None if not found."""
    return _fetch_one(
        "SELECT HospitalId, HospitalName, City, NetworkHospital, Speciality "
        "FROM Hospitals WHERE HospitalId = ?",
        (hospital_id,),
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Call each dbaccess function once.")
    parser.add_argument("customer_id")
    parser.add_argument("policy_number")
    parser.add_argument("claim_id")
    parser.add_argument("hospital_id")
    args = parser.parse_args()

    results = {
        "customer": get_customer(args.customer_id),
        "policy": get_policy(args.policy_number),
        "medical_history": get_medical_history(args.customer_id),
        "claim": get_claim(args.claim_id),
        "claim_documents": get_claim_documents(args.claim_id),
        "hospital": get_hospital(args.hospital_id),
    }
    for name, result in results.items():
        print(f"--- {name} ---")
        print(json.dumps(result, indent=2))

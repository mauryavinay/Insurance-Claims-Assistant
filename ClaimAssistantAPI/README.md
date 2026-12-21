# Claim Assistant API - Database Access

`app/dbaccess.py` provides read-only data-access functions for the `insureclaims` Azure SQL Database using `pyodbc`.

## Setup

1. **Install ODBC Driver 18 for SQL Server**
   Download from https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server and install it.

2. **Install Python dependencies**
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. **Set the connection string environment variable** (credentials are never stored in code)
   ```powershell
   $env:DB_CONNECTION_STRING = "Driver={ODBC Driver 18 for SQL Server};Server=tcp:insureclaims.database.windows.net,1433;Database=<db>;Uid=<user>;Pwd=<password>;Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30;"
   ```

4. **Allow your client IP in the Azure SQL firewall**
   Azure Portal > SQL server `insureclaims` > Networking > Add your client IPv4 address > Save.

## Quick test

```powershell
.\.venv\Scripts\python.exe -m app.dbaccess <customer_id> <policy_number> <claim_id> <hospital_id>
```

## Functions

| Function | Returns |
| --- | --- |
| `get_customer(customer_id)` | `dict` or `None` |
| `get_policy(policy_number)` | `dict` or `None` |
| `get_medical_history(customer_id)` | `list[dict]` (empty if none) |
| `get_claim(claim_id)` | `dict` or `None` |
| `get_claim_documents(claim_id)` | `dict` or `None` |
| `get_hospital(hospital_id)` | `dict` or `None` |

Dates are returned as ISO strings and decimals as floats. A missing `DB_CONNECTION_STRING` raises `DatabaseConfigError`; database failures raise `DatabaseError`.

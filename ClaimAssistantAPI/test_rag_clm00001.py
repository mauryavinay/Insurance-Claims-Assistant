import time
import httpx

RAG_URL = "https://claim-intel-rag-api-e9hkaph8ayfbcyec.centralindia-01.azurewebsites.net/chat"

payload = {
    "query": "CLM00001 Platinum Super policy claim status procedure, mandatory documents and filing deadlines",
    "result_count": 5,
    "environment": "test",
}

started = time.monotonic()
try:
    response = httpx.post(RAG_URL, json=payload, timeout=60.0)
    elapsed = round(time.monotonic() - started, 2)
    print(f"status={response.status_code}")
    print(f"elapsed_seconds={elapsed}")
    print(response.text[:12000])
except Exception as exc:
    elapsed = round(time.monotonic() - started, 2)
    print(f"elapsed_seconds={elapsed}")
    print(f"error={type(exc).__name__}: {exc}")

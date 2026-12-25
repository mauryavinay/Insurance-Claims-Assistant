import time
import httpx

started = time.perf_counter()
response = httpx.post(
    "http://127.0.0.1:5000/api/claims/query",
    json={"claimId": "CLM00001", "query": "claim status"},
    timeout=300,
)
elapsed = round(time.perf_counter() - started, 2)
output = f"status={response.status_code}\nelapsedSeconds={elapsed}\n{response.text[:20000]}\n"
print(output)
with open(r"g:\Training\Principal Architect'\Project 2\AgenticClaimsAssistantPlatform\ClaimAssistantAPI\test_clm00001_full_output.txt", "w", encoding="utf-8") as file:
    file.write(output)

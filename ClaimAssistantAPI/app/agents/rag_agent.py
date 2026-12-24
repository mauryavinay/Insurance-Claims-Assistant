import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

RAG_API_URL = "https://claim-intel-rag-api-e9hkaph8ayfbcyec.centralindia-01.azurewebsites.net/chat"
RAG_DELAY_SECONDS = 30
RAG_502_RETRY_COUNT = 2


class RagAgent:
    """Call the claim policy RAG API once for each querycreationagent query."""

    def __init__(self) -> None:
        self._url = RAG_API_URL

    async def run(self, rag_queries: list[dict[str, str]]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=60.0) as client:
            for index, item in enumerate(rag_queries):
                query = str(item.get("query", "")).strip()
                if not query:
                    continue

                payload = {
                    "query": query,
                    "result_count": 5,
                    "environment": "test",
                }

                status_code: int | None = None
                response_data: Any = None
                error: str | None = None

                for attempt in range(RAG_502_RETRY_COUNT + 1):
                    try:
                        response = await client.post(self._url, json=payload)
                        status_code = response.status_code
                        response.raise_for_status()
                        try:
                            response_data = response.json()
                        except ValueError:
                            response_data = response.text
                        error = None
                        break
                    except httpx.HTTPStatusError as exc:
                        status_code = exc.response.status_code
                        response_data = None
                        error = str(exc)

                        if status_code != 502 or attempt >= RAG_502_RETRY_COUNT:
                            logger.warning(
                                "RAG API returned %s after attempt %s for query: %s",
                                status_code,
                                attempt + 1,
                                query,
                            )
                            break

                        logger.warning(
                            "RAG API returned 502; retrying in %s seconds (attempt %s/%s)",
                            RAG_DELAY_SECONDS,
                            attempt + 2,
                            RAG_502_RETRY_COUNT + 1,
                        )
                        await asyncio.sleep(RAG_DELAY_SECONDS)
                    except httpx.HTTPError as exc:
                        status_code = getattr(exc.response, "status_code", None)
                        response_data = None
                        error = str(exc)
                        logger.exception("RAG API call failed for query: %s", query)
                        break

                results.append(
                    {
                        "topic": item.get("topic", ""),
                        "collection": item.get("collection", ""),
                        "query": query,
                        "payload": payload,
                        "statusCode": status_code,
                        "response": response_data,
                        "error": error,
                        "attempts": attempt + 1,
                    }
                )

                if index < len(rag_queries) - 1:
                    await asyncio.sleep(RAG_DELAY_SECONDS)

        return results

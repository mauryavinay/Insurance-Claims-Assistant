import asyncio
import logging
import time
from typing import Any, Awaitable, Callable

import httpx

logger = logging.getLogger(__name__)

RAG_API_URL = "https://claim-intel-rag-api-e9hkaph8ayfbcyec.centralindia-01.azurewebsites.net/chat"
RAG_DELAY_SECONDS = 2
RAG_502_RETRY_COUNT = 2


class RagAgent:
    """Call the claim policy RAG API once for each querycreationagent query."""

    def __init__(self) -> None:
        self._url = RAG_API_URL

    async def run(
        self,
        rag_queries: list[dict[str, str]],
        policy_id: str = "",
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=60.0) as client:
            for index, item in enumerate(rag_queries):
                query = str(item.get("query", "")).strip()
                if not query:
                    continue

                payload = {
                    "query": query,
                    "policy_id": policy_id,
                    "result_count": 5,
                    "environment": "test",
                }

                if on_progress:
                    await on_progress({
                        "step": f"rag_query_{index + 1}",
                        "status": "started",
                        "label": f"Executing RAG query {index + 1} of {len(rag_queries)}",
                        "queryIndex": index + 1,
                        "queryCount": len(rag_queries),
                        "query": query,
                    })

                status_code: int | None = None
                response_data: Any = None
                error: str | None = None
                query_started = time.perf_counter()

                logger.info(
                    "RAG TIMING claimQueryIndex=%d topic=%s collection=%s stage=start query=%s",
                    index + 1,
                    item.get("topic", ""),
                    item.get("collection", ""),
                    query,
                )

                if on_progress:
                    await on_progress(
                        {
                            "topic": item.get("topic", ""),
                            "collection": item.get("collection", ""),
                            "query": query,
                            "stage": "start",
                            "index": index + 1,
                        }
                    )

                for attempt in range(RAG_502_RETRY_COUNT + 1):
                    attempt_started = time.perf_counter()
                    try:
                        response = await client.post(self._url, json=payload)
                        status_code = response.status_code
                        response.raise_for_status()
                        try:
                            response_data = response.json()
                        except ValueError:
                            response_data = response.text
                        error = None
                        elapsed_time = time.perf_counter() - attempt_started
                        logger.info(
                            "RAG TIMING queryIndex=%d stage=http_attempt status=%s attempt=%d elapsedMs=%.1f",
                            index + 1,
                            status_code,
                            attempt + 1,
                            elapsed_time * 1000,
                        )
                        break
                    except httpx.HTTPStatusError as exc:
                        status_code = exc.response.status_code
                        response_data = None
                        error = str(exc)
                        elapsed_time = time.perf_counter() - attempt_started

                        logger.warning(
                            "RAG TIMING queryIndex=%d stage=http_attempt status=%s attempt=%d elapsedMs=%.1f",
                            index + 1,
                            status_code,
                            attempt + 1,
                            elapsed_time * 1000,
                        )

                        if status_code != 502 or attempt >= RAG_502_RETRY_COUNT:
                            break

                        logger.warning(
                            "RAG TIMING queryIndex=%d stage=502_wait waitSeconds=%d beforeAttempt=%d",
                            index + 1,
                            RAG_DELAY_SECONDS,
                            attempt + 2,
                        )
                        await asyncio.sleep(RAG_DELAY_SECONDS)
                    except httpx.HTTPError as exc:
                        status_code = getattr(exc.response, "status_code", None)
                        response_data = None
                        error = str(exc)
                        logger.warning(
                            "RAG TIMING queryIndex=%d stage=http_error attempt=%d elapsedMs=%.1f error=%s",
                            index + 1,
                            attempt + 1,
                            (time.perf_counter() - attempt_started) * 1000,
                            error,
                        )
                        break

                query_elapsed = time.perf_counter() - query_started
                logger.info(
                    "RAG TIMING queryIndex=%d stage=query_complete elapsedMs=%.1f attempts=%d status=%s",
                    index + 1,
                    query_elapsed * 1000,
                    attempt + 1,
                    status_code,
                )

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
                        "elapsedMs": round(query_elapsed * 1000, 1),
                    }
                )

                if on_progress:
                    await on_progress(
                        {
                            "topic": item.get("topic", ""),
                            "collection": item.get("collection", ""),
                            "query": query,
                            "stage": "complete",
                            "index": index + 1,
                        }
                    )

                if index < len(rag_queries) - 1:
                    logger.info(
                        "RAG TIMING queryIndex=%d stage=between_queries_wait waitSeconds=%d",
                        index + 1,
                        RAG_DELAY_SECONDS,
                    )
                    await asyncio.sleep(RAG_DELAY_SECONDS)

        return results

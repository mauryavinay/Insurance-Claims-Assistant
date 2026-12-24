import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agents.claims_data_agent import create_claims_data_agent
from app.agents.orchestrator import create_orchestrator
from app.agents.query_creation_agent import create_query_creation_agent
from app.agents.rag_agent import RagAgent
from app.tools.claims_tools import get_claim_data

load_dotenv(override=True)
logger = logging.getLogger("claim-assistant-api")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class ClaimQueryRequest(BaseModel):
    claimId: str = Field(min_length=1, max_length=64)
    query: str = Field(min_length=1, max_length=4000)


class ClaimQueryResponse(BaseModel):
    reply: str
    claimData: dict[str, Any]
    ragQueries: list[dict[str, str]] = []
    ragResponses: list[dict[str, Any]] = []


def parse_rag_queries(text: str) -> list[dict[str, str]]:
    """Parse JSON returned by Querycreationagent, accepting a Markdown code fence."""
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("```", 2)[1]
        candidate = candidate.removeprefix("json").strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        logger.warning("Querycreationagent returned non-JSON text")
        return []

    if not isinstance(parsed, list):
        return []

    return [
        {
            "topic": str(item.get("topic", "")),
            "collection": str(item.get("collection", "")),
            "query": str(item.get("query", "")),
        }
        for item in parsed
        if isinstance(item, dict)
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = OpenAIChatCompletionClient(
        model=os.environ["GROQ_MODEL"],
        api_key=os.environ["GROQ_API_KEY"],
        base_url=GROQ_BASE_URL,
    )
    app.state.claims_data_agent = create_claims_data_agent(client)
    app.state.query_creation_agent = create_query_creation_agent(client)
    app.state.rag_agent = RagAgent()
    app.state.orchestrator = create_orchestrator(client)
    yield


app = FastAPI(title="Claim Assistant API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:4200").split(",")],
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
async def health() -> dict[str, object]:
    try:
        from app.dbaccess import _query

        database = _query("SELECT DB_NAME() AS DatabaseName", (), many=False)
        return {"status": "ok", "database": database[0]["DatabaseName"] if database else None}
    except Exception as exc:
        return {"status": "degraded", "databaseError": str(exc)}


@app.post("/api/claims/query", response_model=ClaimQueryResponse)
async def query_claim(body: ClaimQueryRequest, request: Request) -> ClaimQueryResponse:
    prompt = f"Claim ID: {body.claimId}\nUser question: {body.query}"

    try:
        claim_data = get_claim_data(body.claimId)

        claim_result = await request.app.state.claims_data_agent.run(prompt)
        claim_output = claim_result.text or json.dumps(claim_data, ensure_ascii=False)

        query_result = await request.app.state.query_creation_agent.run(claim_output)
        rag_queries = parse_rag_queries(query_result.text or "")

        rag_responses = await request.app.state.rag_agent.run(rag_queries)

        synthesis_prompt = (
            f"Claim ID: {body.claimId}\n"
            f"User question: {body.query}\n\n"
            f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
            f"Claim agent output:\n{claim_output}\n\n"
            f"RAG queries:\n{json.dumps(rag_queries, ensure_ascii=False, indent=2)}\n\n"
            f"RAG responses:\n{json.dumps(rag_responses, ensure_ascii=False, indent=2)}"
        )
        result = await request.app.state.orchestrator.run(synthesis_prompt)
    except Exception:
        logger.exception("Orchestrator run failed")
        raise HTTPException(status_code=502, detail="The claim assistant could not process the request.")

    return ClaimQueryResponse(
        reply=result.text,
        claimData=claim_data,
        ragQueries=rag_queries,
        ragResponses=rag_responses,
    )

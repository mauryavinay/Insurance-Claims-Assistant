import logging
import os
from contextlib import asynccontextmanager

from agent_framework.foundry import FoundryChatClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agents.orchestrator import create_orchestrator

load_dotenv()
logger = logging.getLogger("claim-assistant-api")


class ClaimQueryRequest(BaseModel):
    claimId: str = Field(min_length=1, max_length=64)
    query: str = Field(min_length=1, max_length=4000)


class ClaimQueryResponse(BaseModel):
    reply: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["FOUNDRY_MODEL"],
        credential=DefaultAzureCredential(),
    )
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
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/claims/query", response_model=ClaimQueryResponse)
async def query_claim(body: ClaimQueryRequest, request: Request) -> ClaimQueryResponse:
    prompt = f"Claim ID: {body.claimId}\nUser question: {body.query}"
    try:
        result = await request.app.state.orchestrator.run(prompt)
    except Exception:
        logger.exception("Orchestrator run failed")
        raise HTTPException(status_code=502, detail="The claim assistant could not process the request.")
    return ClaimQueryResponse(reply=result.text)

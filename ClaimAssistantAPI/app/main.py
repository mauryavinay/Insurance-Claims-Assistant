import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Any

from agent_framework.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agents.analysis_agent import create_analysis_agent
from app.agents.claims_data_agent import create_claims_data_agent
from app.agents.orchestrator import create_orchestrator
from app.agents.query_creation_agent import create_query_creation_agent
from app.agents.rag_agent import RagAgent
from app.agents.recommendation_agent import create_recommendation_agent
from app.tools.claims_tools import get_claim_data

load_dotenv(override=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("claim-assistant-api")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def is_too_many_requests_error(exc: Exception) -> bool:
    """Detect Groq/OpenAI-compatible 413 and 429 provider limit errors."""
    text = str(exc).lower()
    return (
        "413" in text
        or "429" in text
        or "request too large" in text
        or "too many requests" in text
        or "tokens per minute" in text
        or "rate limit" in text
        or "requests per day" in text
    )


async def run_agent_with_fallback(primary_agent, fallback_agent, prompt: str):
    """Run on Groq, falling back to DeepInfra after a 413 or 429 limit error."""
    try:
        result = await primary_agent.run(prompt)
        return result, "groq"
    except Exception as exc:
        if not is_too_many_requests_error(exc):
            raise
        logger.warning("Groq returned a 413 or 429 limit error; falling back to DeepInfra")
        result = await fallback_agent.run(prompt)
        return result, "deepinfra"


class ClaimQueryRequest(BaseModel):
    claimId: str = Field(min_length=1, max_length=64)
    query: str = Field(min_length=1, max_length=4000)


class ClaimQueryResponse(BaseModel):
    reply: str
    claimData: dict[str, Any]
    ragQueries: list[dict[str, str]] = []
    ragResponses: list[dict[str, Any]] = []
    analysisData: dict[str, Any] = {}
    recommendationData: dict[str, Any] = {}
    timings: dict[str, float] = {}
    modelProviders: list[str] = []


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


def parse_recommendation(text: str) -> dict[str, Any]:
    """Parse the RecommendationAgent JSON response, including fenced JSON."""
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("```", 2)[1]
        candidate = candidate.removeprefix("json").strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        logger.warning("RecommendationAgent returned non-JSON text")
        return {
            "decision": "ON_HOLD",
            "summary": "",
            "confidence": "low",
            "decisionPoints": [],
            "onHoldRecommendations": [],
            "missingEvidence": [],
            "recommendedNextAction": "Manual review required.",
            "rawRecommendation": text,
        }

    if not isinstance(parsed, dict):
        return {
            "decision": "ON_HOLD",
            "summary": "",
            "confidence": "low",
            "decisionPoints": [],
            "onHoldRecommendations": [],
            "missingEvidence": [],
            "recommendedNextAction": "Manual review required.",
        }

    decision = str(parsed.get("decision", "ON_HOLD")).upper().replace(" ", "_")
    if decision not in {"APPROVED", "REJECTED", "ON_HOLD"}:
        decision = "ON_HOLD"

    decision_points = parsed.get("decisionPoints", [])
    on_hold_recommendations = parsed.get("onHoldRecommendations", [])
    missing_evidence = parsed.get("missingEvidence", [])

    return {
        "decision": decision,
        "summary": str(parsed.get("summary", "")),
        "confidence": str(parsed.get("confidence", "low")).lower(),
        "decisionPoints": [str(point) for point in decision_points[:10]] if isinstance(decision_points, list) else [],
        "onHoldRecommendations": [str(point) for point in on_hold_recommendations] if isinstance(on_hold_recommendations, list) else [],
        "missingEvidence": [str(point) for point in missing_evidence] if isinstance(missing_evidence, list) else [],
        "recommendedNextAction": str(parsed.get("recommendedNextAction", "")),
    }


def parse_analysis(text: str) -> dict[str, Any]:
    """Parse the AnalysisAgent JSON response, including fenced JSON."""
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("```", 2)[1]
        candidate = candidate.removeprefix("json").strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        logger.warning("AnalysisAgent returned non-JSON text")
        return {"summary": "", "conclusion": "", "rawAnalysis": text}

    return parsed if isinstance(parsed, dict) else {"summary": "", "conclusion": "", "rawAnalysis": text}


@asynccontextmanager
async def lifespan(app: FastAPI):
    groq_client = OpenAIChatCompletionClient(
        model=os.environ["GROQ_MODEL"],
        api_key=os.environ["GROQ_API_KEY"],
        base_url=GROQ_BASE_URL,
    )

    deepinfra_api_key = os.environ.get("TestDeepInfraKey") or os.environ.get("DEEPINFRA_API_KEY")
    if not deepinfra_api_key:
        raise RuntimeError("TestDeepInfraKey or DEEPINFRA_API_KEY is not set.")

    deepinfra_client = OpenAIChatCompletionClient(
        model=os.environ["DEEPINFRA_MODEL"],
        api_key=deepinfra_api_key,
        base_url=os.environ["DEEPINFRA_URL"],
    )

    app.state.claims_data_agent = create_claims_data_agent(groq_client)
    app.state.query_creation_agent = create_query_creation_agent(groq_client)
    app.state.rag_agent = RagAgent()
    app.state.orchestrator = create_orchestrator(groq_client)
    app.state.analysis_agent = create_analysis_agent(groq_client)
    app.state.recommendation_agent = create_recommendation_agent(groq_client)

    app.state.claims_data_agent_fallback = create_claims_data_agent(deepinfra_client)
    app.state.query_creation_agent_fallback = create_query_creation_agent(deepinfra_client)
    app.state.orchestrator_fallback = create_orchestrator(deepinfra_client)
    app.state.analysis_agent_fallback = create_analysis_agent(deepinfra_client)
    app.state.recommendation_agent_fallback = create_recommendation_agent(deepinfra_client)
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
    pipeline_started = time.perf_counter()
    timings: dict[str, float] = {}
    model_providers: list[str] = []
    current_stage = "initialization"

    try:
        current_stage = "azure_sql"
        stage_started = time.perf_counter()
        claim_data = get_claim_data(body.claimId)
        timings["azure_sql_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=azure_sql elapsedMs=%.1f", body.claimId, timings["azure_sql_ms"])

        stage_started = time.perf_counter()
        claim_result, claims_provider = await run_agent_with_fallback(
            request.app.state.claims_data_agent,
            request.app.state.claims_data_agent_fallback,
            prompt,
        )
        model_providers.append(f"claims_data_agent={claims_provider}")
        claim_output = claim_result.text or json.dumps(claim_data, ensure_ascii=False)
        timings["claims_data_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=claims_data_agent elapsedMs=%.1f", body.claimId, timings["claims_data_agent_ms"])

        current_stage = "rag_query_creation"
        stage_started = time.perf_counter()
        query_result, query_provider = await run_agent_with_fallback(
            request.app.state.query_creation_agent,
            request.app.state.query_creation_agent_fallback,
            claim_output,
        )
        model_providers.append(f"query_creation_agent={query_provider}")
        rag_queries = parse_rag_queries(query_result.text or "")
        timings["query_creation_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=query_creation_agent elapsedMs=%.1f queryCount=%d", body.claimId, timings["query_creation_agent_ms"], len(rag_queries))

        policy_data = claim_data.get("policy") if isinstance(claim_data.get("policy"), dict) else {}
        policy_id = str(policy_data.get("PlanName", "") if policy_data else "").strip()

        current_stage = "rag_pipeline"
        stage_started = time.perf_counter()
        rag_responses = await request.app.state.rag_agent.run(
            rag_queries,
            policy_id=policy_id,
        )
        timings["rag_pipeline_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=rag_pipeline elapsedMs=%.1f ragResponseCount=%d", body.claimId, timings["rag_pipeline_ms"], len(rag_responses))

        analysis_prompt = (
            f"Claim ID: {body.claimId}\n"
            f"User question: {body.query}\n\n"
            f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
            f"RAG queries:\n{json.dumps(rag_queries, ensure_ascii=False, indent=2)}\n\n"
            f"RAG responses:\n{json.dumps(rag_responses, ensure_ascii=False, indent=2)}"
        )
        stage_started = time.perf_counter()
        current_stage = "analysis_agent"
        analysis_result, analysis_provider = await run_agent_with_fallback(
            request.app.state.analysis_agent,
            request.app.state.analysis_agent_fallback,
            analysis_prompt,
        )
        model_providers.append(f"analysis_agent={analysis_provider}")
        analysis_data = parse_analysis(analysis_result.text or "")
        timings["analysis_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=analysis_agent elapsedMs=%.1f", body.claimId, timings["analysis_agent_ms"])

        recommendation_prompt = (
            f"Claim ID: {body.claimId}\n"
            f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
            f"Analysis data:\n{json.dumps(analysis_data, ensure_ascii=False, indent=2)}"
        )
        current_stage = "recommendation_agent"
        stage_started = time.perf_counter()
        recommendation_result, recommendation_provider = await run_agent_with_fallback(
            request.app.state.recommendation_agent,
            request.app.state.recommendation_agent_fallback,
            recommendation_prompt,
        )
        model_providers.append(f"recommendation_agent={recommendation_provider}")
        recommendation_data = parse_recommendation(recommendation_result.text or "")
        timings["recommendation_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=recommendation_agent elapsedMs=%.1f", body.claimId, timings["recommendation_agent_ms"])

        synthesis_prompt = (
            f"Claim ID: {body.claimId}\n"
            f"User question: {body.query}\n\n"
            f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
            f"Claim agent output:\n{claim_output}\n\n"
            f"RAG queries:\n{json.dumps(rag_queries, ensure_ascii=False, indent=2)}\n\n"
            f"RAG responses:\n{json.dumps(rag_responses, ensure_ascii=False, indent=2)}\n\n"
            f"Analysis data:\n{json.dumps(analysis_data, ensure_ascii=False, indent=2)}\n\n"
            f"Recommendation data:\n{json.dumps(recommendation_data, ensure_ascii=False, indent=2)}"
        )
        current_stage = "final_synthesis"
        stage_started = time.perf_counter()
        result, synthesis_provider = await run_agent_with_fallback(
            request.app.state.orchestrator,
            request.app.state.orchestrator_fallback,
            synthesis_prompt,
        )
        model_providers.append(f"final_synthesis={synthesis_provider}")
        timings["final_synthesis_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
        timings["total_ms"] = round((time.perf_counter() - pipeline_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=final_synthesis elapsedMs=%.1f", body.claimId, timings["final_synthesis_ms"])
        logger.info("TIMING claimId=%s stage=total elapsedMs=%.1f", body.claimId, timings["total_ms"])
    except Exception as exc:
        timings["total_failed_ms"] = round((time.perf_counter() - pipeline_started) * 1000, 1)
        logger.info("TIMING claimId=%s stage=total_failed elapsedMs=%.1f", body.claimId, timings["total_failed_ms"])
        logger.exception("Claim pipeline failed at stage=%s", current_stage)
        raise HTTPException(
            status_code=502,
            detail=f"Stage {current_stage} failed: {type(exc).__name__}: {exc}",
        )

    return ClaimQueryResponse(
        reply=result.text,
        claimData=claim_data,
        ragQueries=rag_queries,
        ragResponses=rag_responses,
        analysisData=analysis_data,
        recommendationData=recommendation_data,
        timings=timings,
        modelProviders=model_providers,
    )


def sse_event(event: str, data: dict[str, Any]) -> str:
    """Serialize one server-sent event."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/claims/query/stream")
async def query_claim_stream(body: ClaimQueryRequest, request: Request) -> StreamingResponse:
    """Execute the claim pipeline and stream user-visible progress before the final response."""
    progress_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def emit_progress(step: str, status: str, label: str, **extra: Any) -> None:
        await progress_queue.put({"step": step, "status": status, "label": label, **extra})

    async def run_pipeline() -> None:
        prompt = f"Claim ID: {body.claimId}\nUser question: {body.query}"
        pipeline_started = time.perf_counter()
        timings: dict[str, float] = {}
        model_providers: list[str] = []
        current_stage = "initialization"

        try:
            await emit_progress("claim_db", "started", "Claim database data fetch started")
            current_stage = "azure_sql"
            stage_started = time.perf_counter()
            claim_data = get_claim_data(body.claimId)
            timings["azure_sql_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            await emit_progress("claim_db", "completed", "Claim database data received", elapsedMs=timings["azure_sql_ms"])

            await emit_progress("claims_data_agent", "started", "Claims data agent started")
            current_stage = "claims_data_agent"
            stage_started = time.perf_counter()
            claim_result, claims_provider = await run_agent_with_fallback(
                request.app.state.claims_data_agent,
                request.app.state.claims_data_agent_fallback,
                prompt,
            )
            claim_output = claim_result.text or json.dumps(claim_data, ensure_ascii=False)
            timings["claims_data_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            model_providers.append(f"claims_data_agent={claims_provider}")
            await emit_progress("claims_data_agent", "completed", "Claims data agent completed", elapsedMs=timings["claims_data_agent_ms"])

            await emit_progress("rag_query_creation", "started", "RAG query creation started")
            current_stage = "rag_query_creation"
            stage_started = time.perf_counter()
            query_result, query_provider = await run_agent_with_fallback(
                request.app.state.query_creation_agent,
                request.app.state.query_creation_agent_fallback,
                claim_output,
            )
            rag_queries = parse_rag_queries(query_result.text or "")
            timings["query_creation_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            model_providers.append(f"query_creation_agent={query_provider}")
            await emit_progress("rag_query_creation", "completed", "RAG queries created", elapsedMs=timings["query_creation_agent_ms"], queryCount=len(rag_queries))

            await emit_progress("rag_pipeline", "started", "RAG query execution started", queryCount=len(rag_queries))
            current_stage = "rag_pipeline"
            stage_started = time.perf_counter()

            async def rag_progress(data: dict[str, Any]) -> None:
                if data.get("status") == "started":
                    await emit_progress(
                        str(data["step"]),
                        "started",
                        str(data["label"]),
                        queryIndex=data.get("queryIndex"),
                        queryCount=data.get("queryCount"),
                        query=data.get("query"),
                    )
                elif data.get("stage") == "complete":
                    await emit_progress(
                        f"rag_query_{data.get('index')}",
                        "completed",
                        f"RAG query {data.get('index')} completed",
                        queryIndex=data.get("index"),
                        topic=data.get("topic"),
                        collection=data.get("collection"),
                        query=data.get("query"),
                    )

            policy_data = claim_data.get("policy") if isinstance(claim_data.get("policy"), dict) else {}
            policy_id = str(policy_data.get("PlanName", "") if policy_data else "").strip()
            rag_responses = await request.app.state.rag_agent.run(
                rag_queries,
                policy_id=policy_id,
                on_progress=rag_progress,
            )
            timings["rag_pipeline_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            await emit_progress("rag_pipeline", "completed", "RAG query execution completed", elapsedMs=timings["rag_pipeline_ms"], ragResponseCount=len(rag_responses))

            await emit_progress("analysis", "started", "Claim and policy analysis started")
            analysis_prompt = (
                f"Claim ID: {body.claimId}\n"
                f"User question: {body.query}\n\n"
                f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
                f"RAG queries:\n{json.dumps(rag_queries, ensure_ascii=False, indent=2)}\n\n"
                f"RAG responses:\n{json.dumps(rag_responses, ensure_ascii=False, indent=2)}"
            )
            stage_started = time.perf_counter()
            current_stage = "analysis_agent"
            analysis_result, analysis_provider = await run_agent_with_fallback(
                request.app.state.analysis_agent,
                request.app.state.analysis_agent_fallback,
                analysis_prompt,
            )
            model_providers.append(f"analysis_agent={analysis_provider}")
            analysis_data = parse_analysis(analysis_result.text or "")
            timings["analysis_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            await emit_progress("analysis", "completed", "Claim and policy analysis completed", elapsedMs=timings["analysis_agent_ms"])

            await emit_progress("recommendation", "started", "Recommendation step started")
            recommendation_prompt = (
                f"Claim ID: {body.claimId}\n"
                f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
                f"Analysis data:\n{json.dumps(analysis_data, ensure_ascii=False, indent=2)}"
            )
            current_stage = "recommendation_agent"
            stage_started = time.perf_counter()
            recommendation_result, recommendation_provider = await run_agent_with_fallback(
                request.app.state.recommendation_agent,
                request.app.state.recommendation_agent_fallback,
                recommendation_prompt,
            )
            model_providers.append(f"recommendation_agent={recommendation_provider}")
            recommendation_data = parse_recommendation(recommendation_result.text or "")
            timings["recommendation_agent_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            await emit_progress("recommendation", "completed", "Recommendation completed", elapsedMs=timings["recommendation_agent_ms"], decision=recommendation_data.get("decision"))

            await emit_progress("final_synthesis", "started", "Preparing final response")
            synthesis_prompt = (
                f"Claim ID: {body.claimId}\n"
                f"User question: {body.query}\n\n"
                f"Claim database data:\n{json.dumps(claim_data, ensure_ascii=False, indent=2)}\n\n"
                f"Claim agent output:\n{claim_output}\n\n"
                f"RAG queries:\n{json.dumps(rag_queries, ensure_ascii=False, indent=2)}\n\n"
                f"RAG responses:\n{json.dumps(rag_responses, ensure_ascii=False, indent=2)}\n\n"
                f"Analysis data:\n{json.dumps(analysis_data, ensure_ascii=False, indent=2)}\n\n"
                f"Recommendation data:\n{json.dumps(recommendation_data, ensure_ascii=False, indent=2)}"
            )
            current_stage = "final_synthesis"
            stage_started = time.perf_counter()
            result, synthesis_provider = await run_agent_with_fallback(
                request.app.state.orchestrator,
                request.app.state.orchestrator_fallback,
                synthesis_prompt,
            )
            model_providers.append(f"final_synthesis={synthesis_provider}")
            timings["final_synthesis_ms"] = round((time.perf_counter() - stage_started) * 1000, 1)
            timings["total_ms"] = round((time.perf_counter() - pipeline_started) * 1000, 1)
            await emit_progress("final_synthesis", "completed", "Final response prepared", elapsedMs=timings["final_synthesis_ms"])

            final_response = ClaimQueryResponse(
                reply=result.text,
                claimData=claim_data,
                ragQueries=rag_queries,
                ragResponses=rag_responses,
                analysisData=analysis_data,
                recommendationData=recommendation_data,
                timings=timings,
                modelProviders=model_providers,
            )
            await progress_queue.put({"type": "complete", "data": final_response.model_dump()})
        except Exception as exc:
            logger.exception("Streaming claim pipeline failed at stage=%s", current_stage)
            await progress_queue.put({
                "type": "error",
                "detail": f"Stage {current_stage} failed: {type(exc).__name__}: {exc}",
            })

    async def event_stream():
        pipeline_task = asyncio.create_task(run_pipeline())
        try:
            while True:
                event = await progress_queue.get()
                if event.get("type") == "complete":
                    yield sse_event("complete", event["data"])
                    break
                if event.get("type") == "error":
                    yield sse_event("error", {"detail": event["detail"]})
                    break
                yield sse_event("progress", event)
        finally:
            if not pipeline_task.done():
                pipeline_task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

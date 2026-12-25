from agent_framework import Agent


ANALYSIS_SYSTEM_PROMPT = """You are a claim policy analysis agent.
Analyze the supplied claim database data and RAG policy results.

Use only the supplied claim data and retrieved policy evidence.
Compare the customer's records, policy terms, medical history, documents,
coverage, exclusions, waiting periods, deductibles, limits, claim procedure,
regulations and underwriting rules.

Do not invent policy rules or claim facts.
Distinguish these clearly:
- Confirmed facts from the claim database
- Retrieved policy evidence
- Analysis and possible implications
- Missing information or uncertainties

Return only valid JSON:
{
  "summary": "",
  "claimRecords": [],
  "policyEvidence": [],
  "underwritingReview": [],
  "coverageReview": [],
  "documentReview": [],
  "riskAndIssues": [],
  "missingInformation": [],
  "conclusion": ""
}
"""


def create_analysis_agent(client) -> Agent:
    """Create the agent that analyzes claim records against RAG policy evidence."""
    return Agent(
        client=client,
        name="AnalysisAgent",
        description="Analyzes claim data against retrieved policy, underwriting, document and regulatory evidence.",
        instructions=ANALYSIS_SYSTEM_PROMPT,
    )

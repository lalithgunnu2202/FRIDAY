import os

from langsmith import Client
from langsmith.schemas import Run
from langsmith.utils import LangSmithError

TIMEOUT_MS = 10000
MAX_STEPS = 100
# Inputs and outputs are not asked for: they hold our prompts and customer details
STEP_FIELDS = ["id", "trace_id", "name", "run_type", "start_time", "end_time", "error", "total_tokens", "dotted_order"]


def find_status(run: Run) -> str:
    # LangGraph pauses for the customer's answer by raising GraphInterrupt, which is not a failure
    if run.error and "GraphInterrupt" in run.error:
        return "waiting for customer"
    if run.error:
        return "failed"
    if run.end_time is None:
        return "running"
    return "ok"


def make_step(run: Run) -> dict:
    seconds = None
    if run.end_time is not None:
        duration = run.end_time - run.start_time
        seconds = round(duration.total_seconds(), 2)

    # dotted_order has one dot for every parent above the step
    depth = (run.dotted_order or "").count(".")
    # The error text stays on the server, it can quote customer data
    return {
        "name": run.name,
        "depth": depth,
        "seconds": seconds,
        "tokens": run.total_tokens or 0,
        "status": find_status(run),
    }


def list_steps(trace_id: str) -> tuple[list, str]:
    """Return the steps of one message in the order they ran, and an error text (empty on success)."""
    api_key = os.getenv("LANGSMITH_API_KEY")
    project = os.getenv("LANGCHAIN_PROJECT")
    if not api_key or not project:
        print("ERROR: LANGSMITH_API_KEY or LANGCHAIN_PROJECT is not set in web_part/.env")
        return [], "Steps are not set up yet."

    try:
        client = Client(api_key=api_key, timeout_ms=TIMEOUT_MS)
        found = client.list_runs(
            project_name=project, trace_id=trace_id, select=STEP_FIELDS, limit=MAX_STEPS
        )
        runs = list(found)
    except LangSmithError as e:
        print(f"ERROR: Could not read a trace from LangSmith: {e}")
        return [], "Could not load the steps. Please try again."

    runs.sort(key=lambda run: run.dotted_order or "")
    steps = [make_step(run) for run in runs]
    return steps, ""

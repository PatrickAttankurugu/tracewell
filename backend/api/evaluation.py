"""Agent-eval results. Runs are produced offline by ``python -m backend.eval.run`` and
stored as JSON in backend/eval/results/. This API only reads them."""
import json
import re

from fastapi import APIRouter, HTTPException

from backend.eval.runner import RESULTS_DIR, load_case_file

router = APIRouter(prefix="/api/v1/evaluation", tags=["Evaluation"])

_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def _load(name: str) -> dict:
    if not _NAME.match(name):
        raise HTTPException(status_code=400, detail="Invalid run name")
    path = RESULTS_DIR / f"{name}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Run not found")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@router.get("/runs")
async def list_runs():
    """Summaries of every stored eval run, newest first."""
    runs = []
    if RESULTS_DIR.is_dir():
        for path in RESULTS_DIR.glob("*.json"):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            runs.append({"name": path.stem, "run": data.get("run", {}), "summary": data.get("summary", {})})
    runs.sort(key=lambda r: r["run"].get("started_at", ""), reverse=True)
    return {"runs": runs}


@router.get("/runs/{name}")
async def get_run(name: str):
    """Full run: per-case scores and the trace of every agent step."""
    return _load(name)


@router.get("/cases")
async def get_cases():
    """The held-out case set with expected outcomes."""
    return load_case_file()

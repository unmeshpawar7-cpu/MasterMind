"""Pipeline monitoring (admins): run history, data quality, rejected rows, and starting or resuming runs."""
from fastapi import APIRouter, Query, Response

from app.api.deps import Admin, Pipeline
from app.api.errors import responses
from app.api.limits import MAX_ID, RecordId
from app.api.v2.pipeline_schemas import (PipelineRunOut, PipelineRunPage, PipelineSourceOut, PipelineSummaryOut,
                                         RejectionKind, RejectionPage, RunRequest, RunStatus)
from app.api.v2.schemas import next_offset

router = APIRouter(prefix="/pipeline", tags=["v2: data pipeline"])
PATH = "/api/v2/pipeline/runs"


@router.get("/summary", response_model=PipelineSummaryOut, responses=responses(401, 403))
def summary(admin: Admin, pipeline: Pipeline) -> dict:
    """Runs by status, totals over every run, rejected rows by rule, and the latest runs."""
    return pipeline.summary()


@router.get("/sources", response_model=list[PipelineSourceOut], responses=responses(401, 403))
def sources(admin: Admin, pipeline: Pipeline) -> list[dict]:
    """The files that can be run, and the run that already loaded each one's exact content."""
    return pipeline.sources()


@router.get("/runs", response_model=PipelineRunPage, responses=responses(401, 403))
def list_runs(admin: Admin, pipeline: Pipeline, status: RunStatus | None = None,
              limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0, le=MAX_ID)) -> PipelineRunPage:
    rows, total = pipeline.runs(status=status, limit=limit, offset=offset)
    return PipelineRunPage(items=rows, total=total, limit=limit, offset=offset,
                           next_offset=next_offset(offset, limit, total))


@router.post("/runs", response_model=PipelineRunOut, status_code=201, responses=responses(400, 401, 403))
def start_run(body: RunRequest, admin: Admin, pipeline: Pipeline, response: Response) -> dict:
    """Run one source now. The run is recorded whatever happens: look at its status (it may be blocked or failed)."""
    run = pipeline.start(admin, body.source, strict=body.strict, force=body.force)
    response.headers["Location"] = f"{PATH}/{run['run_id']}"
    return run


@router.get("/runs/{run_id}", response_model=PipelineRunOut, responses=responses(401, 403, 404))
def get_run(run_id: RecordId, admin: Admin, pipeline: Pipeline) -> dict:
    return pipeline.run(run_id)


@router.post("/runs/{run_id}/resume", response_model=PipelineRunOut, responses=responses(401, 403, 404, 409))
def resume_run(run_id: RecordId, admin: Admin, pipeline: Pipeline) -> dict:
    """Continue a failed run from its checkpoint: finished stages are not repeated."""
    return pipeline.resume(run_id)


@router.get("/runs/{run_id}/rejections", response_model=RejectionPage, responses=responses(401, 403, 404))
def rejections(run_id: RecordId, admin: Admin, pipeline: Pipeline, kind: RejectionKind | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=MAX_ID)) -> RejectionPage:
    """The rows this run set aside, each with the rule it broke and the row as it arrived."""
    rows, total = pipeline.rejections(run_id, kind=kind, limit=limit, offset=offset)
    return RejectionPage(items=rows, total=total, limit=limit, offset=offset,
                         next_offset=next_offset(offset, limit, total))

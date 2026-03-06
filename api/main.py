import asyncio
import json
import logging
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from sse_starlette.sse import EventSourceResponse

from agent.core import JobMatchingAgent
from agent.resume_parser import ResumeParser
from api.dependencies import (
    get_agent,
    get_scheduler,
    get_storage,
    get_tracker,
)
from api.models import HealthResponse, ProfileValidationResponse
from config import Config
from models.schemas import AgentResult, CandidateProfile, JobListing
from utils.storage import ResultStorage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Validate environment variables on startup."""

    try:
        Config.validate()
        logger.info("Environment variables validated successfully on startup.")
    except ValueError as exc:
        logger.error("Startup configuration error: %s", exc)
    yield


def _build_app() -> FastAPI:
    app = FastAPI(title="Job Matching Agent API", version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):  # type: ignore[override]
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        logger.info(
            "%s %s - Status: %s - Took: %.3fs",
            request.method,
            request.url.path,
            response.status_code,
            process_time,
        )
        return response

    @app.exception_handler(Exception)
    async def global_exception_handler(  # type: ignore[override]
        request: Request, exc: Exception
    ):
        logger.error("Unhandled exception: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An internal server error occurred.",
                "message": str(exc),
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(  # type: ignore[override]
        request: Request, exc: RequestValidationError
    ):
        errors = [f"{err['loc'][-1]}: {err['msg']}" for err in exc.errors()]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"valid": False, "errors": errors},
        )

    @app.get("/api/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        return HealthResponse(status="ok", version="1.0.0", timestamp=datetime.now())

    @app.post("/api/run", response_model=AgentResult)
    async def run_agent(  # type: ignore[override]
        profile: CandidateProfile,
        background_tasks: BackgroundTasks,
        agent: JobMatchingAgent = Depends(get_agent),
        storage: ResultStorage = Depends(get_storage),
    ) -> AgentResult:
        try:
            result = await asyncio.to_thread(agent.run, profile)
            background_tasks.add_task(storage.save_result, result)
            return result
        except Exception as exc:  # pragma: no cover - runtime safety
            logger.error("Error during agent execution: %s", exc)
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/api/run/stream")
    async def run_progress_stream():  # type: ignore[override]
        async def event_generator():
            steps = [
                "Searching LinkedIn...",
                "Searching Glassdoor...",
                "Analyzing job requirements...",
                "Computing match scores...",
                "Generating recommendations...",
            ]
            for step in steps:
                await asyncio.sleep(2.5)
                yield {
                    "data": json.dumps(
                        {"step": step, "timestamp": datetime.now().isoformat()}
                    )
                }
            yield {"data": json.dumps({"step": "Complete", "status": "done"})}

        return EventSourceResponse(event_generator())

    @app.get("/api/runs")
    async def get_runs(  # type: ignore[override]
        storage: ResultStorage = Depends(get_storage),
    ):
        return storage.list_runs(limit=20)

    @app.get("/api/runs/{run_id}", response_model=AgentResult)
    async def get_run_by_id(  # type: ignore[override]
        run_id: int, storage: ResultStorage = Depends(get_storage)
    ) -> AgentResult:
        result = storage.load_result(run_id)
        if not result:
            raise HTTPException(status_code=404, detail=f"Run ID {run_id} not found.")
        return result

    @app.get("/api/runs/{run_id}/jobs", response_model=List[JobListing])
    async def get_run_jobs(  # type: ignore[override]
        run_id: int,
        min_match_score: Optional[float] = 0.0,
        work_mode: Optional[str] = None,
        limit: Optional[int] = 100,
        storage: ResultStorage = Depends(get_storage),
    ) -> List[JobListing]:
        result = storage.load_result(run_id)
        if not result:
            raise HTTPException(status_code=404, detail=f"Run ID {run_id} not found.")

        filtered_jobs = result.jobs
        if min_match_score and min_match_score > 0:
            filtered_jobs = [job for job in filtered_jobs if job.match_score >= min_match_score]
        if work_mode and work_mode.lower() != "any":
            filtered_jobs = [
                job for job in filtered_jobs if job.work_mode.lower() == work_mode.lower()
            ]
        return filtered_jobs[: limit or len(filtered_jobs)]

    @app.get("/api/profile/example")
    async def get_example_profile():  # type: ignore[override]
        example_path = Path("data/profiles/example_profile.json")
        if not example_path.exists():
            raise HTTPException(status_code=404, detail="Example profile not found.")
        with example_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    @app.post("/api/profile/validate", response_model=ProfileValidationResponse)
    async def validate_profile(payload: dict) -> ProfileValidationResponse:
        try:
            CandidateProfile.model_validate(payload)
            return ProfileValidationResponse(valid=True, errors=[])
        except ValidationError as exc:
            errors = [f"{err['loc'][0]}: {err['msg']}" for err in exc.errors()]
            return ProfileValidationResponse(valid=False, errors=errors)

    # ------------------------------------------------------------------
    # Resume parsing endpoints
    # ------------------------------------------------------------------
    @app.post("/api/resume/upload", response_model=CandidateProfile)
    async def upload_resume(file: UploadFile = File(...)) -> CandidateProfile:  # type: ignore[override]
        temp_path = Path(f"temp_{file.filename}")
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        parser = ResumeParser()
        try:
            profile = parser.parse_resume(str(temp_path))
            return profile
        finally:
            try:
                temp_path.unlink()
            except FileNotFoundError:
                pass

    # ------------------------------------------------------------------
    # Tracker endpoints
    # ------------------------------------------------------------------
    tracker = get_tracker()

    class TrackerStatusUpdate(BaseModel):
        status: str
        notes: str = ""

    @app.post("/api/tracker/save")
    async def tracker_save(payload: dict):  # type: ignore[override]
        try:
            job = JobListing.model_validate(payload["job"])
        except (KeyError, ValidationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        run_id = payload.get("run_id")
        if not isinstance(run_id, int):
            raise HTTPException(status_code=400, detail="run_id must be provided as an integer")

        app_id = tracker.save_job(job, run_id)
        return {"id": app_id}

    @app.put("/api/tracker/{application_id}/status")
    async def tracker_update_status(  # type: ignore[override]
        application_id: int, payload: TrackerStatusUpdate
    ):
        tracker.update_status(application_id, payload.status, payload.notes)
        return {"success": True}

    @app.get("/api/tracker/pipeline")
    async def tracker_pipeline():  # type: ignore[override]
        return tracker.get_pipeline()

    @app.get("/api/tracker/stats")
    async def tracker_stats():  # type: ignore[override]
        return tracker.get_stats()

    # ------------------------------------------------------------------
    # Scheduler endpoints
    # ------------------------------------------------------------------
    scheduler = get_scheduler()

    class ScheduleRequest(BaseModel):
        profile_path: str
        frequency: str
        email: str

    @app.post("/api/schedule")
    async def create_schedule(payload: ScheduleRequest):  # type: ignore[override]
        schedule_id = scheduler.schedule_profile(
            profile_path=payload.profile_path,
            frequency=payload.frequency,
            email=payload.email,
        )
        return {"id": schedule_id}

    @app.get("/api/schedule")
    async def list_schedules():  # type: ignore[override]
        return scheduler.list_schedules()

    @app.delete("/api/schedule/{schedule_id}")
    async def delete_schedule(schedule_id: str):  # type: ignore[override]
        removed = scheduler.remove_schedule(schedule_id)
        if not removed:
            raise HTTPException(status_code=404, detail="Schedule not found")
        return {"success": True}

    return app


app = _build_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)

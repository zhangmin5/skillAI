"""API v1 router — aggregates all module routers."""

from fastapi import APIRouter

from src.api.v1.agent_stream import router as agent_stream_router
from src.api.v1.agents import router as agents_router
from src.api.v1.auth import router as auth_router
from src.api.v1.executions import router as executions_router
from src.api.v1.health import router as health_router
from src.api.v1.models import router as models_router
from src.api.v1.monitor import router as monitor_router
from src.api.v1.skills import router as skills_router
from src.api.v1.workflow_stream import router as workflow_stream_router
from src.api.v1.workflows import router as workflows_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
api_router.include_router(skills_router, prefix="/skills", tags=["Skills"])
api_router.include_router(executions_router, prefix="/executions", tags=["Executions"])
api_router.include_router(workflows_router, prefix="/workflows", tags=["Workflows"])
api_router.include_router(workflow_stream_router, prefix="/workflows", tags=["Workflow Runs"])
api_router.include_router(agents_router, prefix="/agents", tags=["Agents"])
api_router.include_router(agent_stream_router, prefix="/agents", tags=["Agent SSE"])
api_router.include_router(models_router, prefix="/models", tags=["Models"])
api_router.include_router(monitor_router, prefix="/monitor", tags=["Monitoring"])

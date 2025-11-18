#!/usr/bin/env python3
"""
Instagram Video Analyzer MCP Server

This MCP server provides tools for analyzing Instagram videos using AI.
Connects to the Instagram Video Analyzer API to process videos and return detailed analyses.

Available Tools:
- analyze_instagram_video: Complete video analysis
- get_video_info: Basic video information
- get_job_status: Analysis job status
- list_recent_analyses: List recent analyses
- cancel_job: Cancel a running job
- get_system_stats: System statistics

Available Resources:
- analysis://{job_id}: Result of a specific analysis
- jobs://recent: List of recent jobs
- stats://system: System statistics
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

import httpx
from pydantic import BaseModel, Field

from mcp.server.fastmcp import FastMCP, Context
from mcp.server.models import InitializationOptions

# Logging configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Server configuration
API_BASE_URL = "http://localhost:8000"
REQUEST_TIMEOUT = 300.0  # 5 minutes
MAX_RETRIES = 3

# Pydantic models for validation
class AnalysisRequest(BaseModel):
    """Model for analysis request"""
    url: str = Field(description="Instagram video URL")
    analysis_type: str = Field(
        default="comprehensive",
        description="Analysis type: comprehensive, summary, transcription, visual_description, editing_analysis"
    )

class JobStatusResponse(BaseModel):
    """Model for job status response"""
    job_id: str
    status: str
    progress: int
    created_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    analysis_result: Optional[Dict[str, Any]] = None

class SystemStats(BaseModel):
    """Model for system statistics"""
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    pending_jobs: int
    success_rate: float
    average_processing_time: Optional[float] = None

# Global HTTP client
http_client: Optional[httpx.AsyncClient] = None

@asynccontextmanager
async def app_lifespan(server: FastMCP) -> AsyncIterator[Dict[str, Any]]:
    """Manages application lifecycle"""
    global http_client

    # Initialization
    logger.info("🚀 Starting Instagram Video Analyzer MCP Server...")
    http_client = httpx.AsyncClient(
        base_url=API_BASE_URL,
        timeout=httpx.Timeout(REQUEST_TIMEOUT),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)
    )

    # Check if API is available
    try:
        response = await http_client.get("/health")
        if response.status_code == 200:
            logger.info("✅ Connection to API established")
        else:
            logger.warning(f"⚠️ API responded with status {response.status_code}")
    except Exception as e:
        logger.error(f"❌ Error connecting to API: {e}")

    try:
        yield {"http_client": http_client}
    finally:
        # Cleanup
        logger.info("🔄 Shutting down Instagram Video Analyzer MCP Server...")
        if http_client:
            await http_client.aclose()
        logger.info("✅ Server shut down successfully")

# Create MCP server
mcp = FastMCP(
    name="Instagram Video Analyzer",
    lifespan=app_lifespan
)

# ============================================================================
# TOOLS
# ============================================================================

@mcp.tool()
async def analyze_instagram_video(
    url: str,
    analysis_type: str = "comprehensive",
    *,
    ctx: Context
) -> Dict[str, Any]:
    """
    Analyze an Instagram video using AI.

    Args:
        url: Instagram video URL (reel, IGTV, or video post)
        analysis_type: Type of analysis - comprehensive, summary, transcription, visual_description, editing_analysis

    Returns:
        Analysis result with job_id and status
    """
    await ctx.info(f"🎬 Starting video analysis: {url}")
    
    # Validate analysis type
    valid_types = ["comprehensive", "summary", "transcription", "visual_description", "editing_analysis"]
    if analysis_type not in valid_types:
        await ctx.error(f"Invalid analysis type: {analysis_type}")
        raise ValueError(f"Analysis type must be one of: {', '.join(valid_types)}")
    
    # Validate Instagram URL
    if not any(domain in url for domain in ["instagram.com", "instagr.am"]):
        await ctx.error("URL is not from Instagram")
        raise ValueError("URL must be from Instagram")

    try:
        # Make API request
        payload = {
            "instagram_url": url,
            "analysis_type": analysis_type
        }

        response = await http_client.post("/api/video/analyze", json=payload)

        if response.status_code == 200:
            result = response.json()
            job_id = result.get("job_id")

            await ctx.info(f"✅ Job created successfully: {job_id}")

            # Wait for analysis completion
            await ctx.info("⏳ Waiting for analysis completion...")
            final_result = await _wait_for_completion(job_id, ctx)

            return {
                "success": True,
                "job_id": job_id,
                "status": "completed",
                "analysis": final_result
            }
        else:
            error_msg = f"API error: {response.status_code} - {response.text}"
            await ctx.error(error_msg)
            return {
                "success": False,
                "error": error_msg
            }

    except Exception as e:
        error_msg = f"Error processing analysis: {str(e)}"
        await ctx.error(error_msg)
        return {
            "success": False,
            "error": error_msg
        }

@mcp.tool()
async def get_job_status(job_id: str, *, ctx: Context) -> Dict[str, Any]:
    """
    Check the status of an analysis job.

    Args:
        job_id: Analysis job ID

    Returns:
        Current job status
    """
    await ctx.debug(f"🔍 Checking job status: {job_id}")

    try:
        response = await http_client.get(f"/api/video/status/{job_id}")

        if response.status_code == 200:
            result = response.json()
            await ctx.debug(f"Status retrieved: {result.get('status')}")
            return result
        else:
            error_msg = f"Error retrieving status: {response.status_code}"
            await ctx.error(error_msg)
            return {"error": error_msg}

    except Exception as e:
        error_msg = f"Error checking status: {str(e)}"
        await ctx.error(error_msg)
        return {"error": error_msg}

@mcp.tool()
async def list_recent_analyses(
    limit: int = 10,
    page: int = 1,
    *,
    ctx: Context
) -> Dict[str, Any]:
    """
    List recent analyses.

    Args:
        limit: Maximum number of analyses to return (default: 10)
        page: Page for pagination (default: 1)

    Returns:
        List of recent analyses
    """
    await ctx.debug(f"📋 Listing recent analyses (limit: {limit}, page: {page})")

    try:
        params = {"per_page": limit, "page": page}
        response = await http_client.get("/api/jobs", params=params)

        if response.status_code == 200:
            result = response.json()
            await ctx.info(f"✅ Found {len(result.get('jobs', []))} analyses")
            return result
        else:
            error_msg = f"Error listing analyses: {response.status_code}"
            await ctx.error(error_msg)
            return {"error": error_msg}

    except Exception as e:
        error_msg = f"Error listing analyses: {str(e)}"
        await ctx.error(error_msg)
        return {"error": error_msg}

@mcp.tool()
async def cancel_job(job_id: str, *, ctx: Context) -> Dict[str, Any]:
    """
    Cancel a running analysis job.

    Args:
        job_id: ID of the job to cancel

    Returns:
        Result of the cancellation operation
    """
    await ctx.info(f"🛑 Cancelling job: {job_id}")

    try:
        response = await http_client.post(f"/api/jobs/{job_id}/cancel")

        if response.status_code == 200:
            await ctx.info("✅ Job cancelled successfully")
            return {"success": True, "message": "Job cancelled successfully"}
        else:
            error_msg = f"Error cancelling job: {response.status_code}"
            await ctx.error(error_msg)
            return {"success": False, "error": error_msg}

    except Exception as e:
        error_msg = f"Error cancelling job: {str(e)}"
        await ctx.error(error_msg)
        return {"success": False, "error": error_msg}

@mcp.tool()
async def get_system_stats(*, ctx: Context) -> Dict[str, Any]:
    """
    Get analysis system statistics.

    Returns:
        System statistics
    """
    await ctx.debug("📊 Retrieving system statistics")

    try:
        response = await http_client.get("/api/jobs/stats")

        if response.status_code == 200:
            result = response.json()
            await ctx.debug("✅ Statistics retrieved")
            return result
        else:
            error_msg = f"Error retrieving statistics: {response.status_code}"
            await ctx.error(error_msg)
            return {"error": error_msg}

    except Exception as e:
        error_msg = f"Error retrieving statistics: {str(e)}"
        await ctx.error(error_msg)
        return {"error": error_msg}

@mcp.tool()
async def get_video_info(url: str, *, ctx: Context) -> Dict[str, Any]:
    """
    Get basic information from an Instagram video without full analysis.

    Args:
        url: Instagram video URL

    Returns:
        Basic video information
    """
    await ctx.info(f"ℹ️ Retrieving video information: {url}")

    # Validate Instagram URL
    if not any(domain in url for domain in ["instagram.com", "instagr.am"]):
        await ctx.error("URL is not from Instagram")
        raise ValueError("URL must be from Instagram")

    try:
        # For now, return basic information
        # In a complete implementation, this could use Instaloader directly
        return {
            "url": url,
            "platform": "Instagram",
            "status": "Valid URL",
            "note": "For complete analysis, use analyze_instagram_video"
        }

    except Exception as e:
        error_msg = f"Error retrieving information: {str(e)}"
        await ctx.error(error_msg)
        return {"error": error_msg}

# ============================================================================
# RESOURCES
# ============================================================================

@mcp.resource("analysis://{job_id}")
async def get_analysis_result(job_id: str) -> str:
    """
    Get the result of a specific analysis.

    Args:
        job_id: Analysis job ID

    Returns:
        Analysis result in JSON format
    """
    try:
        response = await http_client.get(f"/api/video/status/{job_id}")

        if response.status_code == 200:
            result = response.json()
            return json.dumps(result, indent=2, ensure_ascii=False)
        else:
            return json.dumps({"error": f"Error retrieving analysis: {response.status_code}"})

    except Exception as e:
        return json.dumps({"error": f"Error retrieving analysis: {str(e)}"})

@mcp.resource("jobs://recent")
async def get_recent_jobs() -> str:
    """
    Get list of recent jobs.

    Returns:
        List of jobs in JSON format
    """
    try:
        response = await http_client.get("/api/jobs?per_page=20")

        if response.status_code == 200:
            result = response.json()
            return json.dumps(result, indent=2, ensure_ascii=False)
        else:
            return json.dumps({"error": f"Error retrieving jobs: {response.status_code}"})

    except Exception as e:
        return json.dumps({"error": f"Error retrieving jobs: {str(e)}"})

@mcp.resource("stats://system")
async def get_system_statistics() -> str:
    """
    Get system statistics.

    Returns:
        Statistics in JSON format
    """
    try:
        response = await http_client.get("/api/jobs/stats")

        if response.status_code == 200:
            result = response.json()
            return json.dumps(result, indent=2, ensure_ascii=False)
        else:
            return json.dumps({"error": f"Error retrieving statistics: {response.status_code}"})

    except Exception as e:
        return json.dumps({"error": f"Error retrieving statistics: {str(e)}"})

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

async def _wait_for_completion(job_id: str, ctx: Context, max_wait: int = 300) -> Dict[str, Any]:
    """
    Wait for job completion.

    Args:
        job_id: Job ID
        ctx: Context for logging
        max_wait: Maximum wait time in seconds

    Returns:
        Analysis result
    """
    waited = 0
    while waited < max_wait:
        try:
            response = await http_client.get(f"/api/video/status/{job_id}")

            if response.status_code == 200:
                status_data = response.json()
                status = status_data.get("status")
                progress = status_data.get("progress", 0)

                await ctx.debug(f"Status: {status}, Progress: {progress}%")

                if status == "completed":
                    await ctx.info("🎉 Analysis completed successfully!")
                    return status_data.get("analysis_result", {})
                elif status == "failed":
                    error = status_data.get("error_message", "Unknown error")
                    await ctx.error(f"Analysis failed: {error}")
                    raise Exception(f"Analysis failed: {error}")

                # Wait before next check
                await asyncio.sleep(5)
                waited += 5
            else:
                await ctx.error(f"Error checking status: {response.status_code}")
                raise Exception(f"Error checking status: {response.status_code}")

        except Exception as e:
            await ctx.error(f"Error during wait: {str(e)}")
            raise

    await ctx.error("Timeout waiting for analysis completion")
    raise Exception("Timeout waiting for analysis completion")

# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    """Main entry point for the MCP server"""
    logger.info("🎬 Instagram Video Analyzer MCP Server")
    logger.info("📡 Connecting to API at: " + API_BASE_URL)
    mcp.run()

if __name__ == "__main__":
    main()

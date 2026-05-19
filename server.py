from fastapi import FastAPI, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import subprocess
import os
import json
import sys
import asyncio
from typing import List, Optional
from pathlib import Path
from colorful_logs import strip_ansi_codes
from config import DEFAULT_OBS_PATH

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    os.makedirs("clips", exist_ok=True)
    os.makedirs("assets/luts", exist_ok=True)
    print("Startup: Directories initialized.")
    yield
    # Shutdown logic

app = FastAPI(lifespan=lifespan)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global tracker for active connections and process
active_connections: List[WebSocket] = []
active_process: Optional[asyncio.subprocess.Process] = None

class ProcessRequest(BaseModel):
    stream_input: Optional[str] = None
    video_path: Optional[str] = None
    skip_detection: bool = False
    skip_extraction: bool = False
    vertical: bool = False
    upload: bool = False
    lut: Optional[str] = None
    use_obs: bool = False
    long_video: bool = False

@app.websocket("/ws/logs")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            # Receive input from UI
            data = await websocket.receive_text()
            if active_process and active_process.stdin:
                active_process.stdin.write(f"{data}\n".encode())
                await active_process.stdin.drain()
    except WebSocketDisconnect:
        if websocket in active_connections:
            active_connections.remove(websocket)
    except Exception:
        if websocket in active_connections:
            active_connections.remove(websocket)

async def broadcast_log(message: str):
    clean_message = strip_ansi_codes(message)
    # Use list copy to avoid modification during iteration
    for connection in list(active_connections):
        try:
            await connection.send_text(json.dumps({"message": clean_message}))
        except Exception:
            if connection in active_connections:
                active_connections.remove(connection)

@app.get("/api/luts")
async def get_luts():
    luts_dir = Path("assets/luts")
    if not luts_dir.exists():
        return []
    luts = [f.stem for f in luts_dir.glob("*.cube")]
    return luts

@app.get("/api/config")
async def get_config():
    with open("clipper_config.json", "r") as f:
        return json.load(f)

@app.post("/api/config")
async def update_config(config: dict):
    with open("clipper_config.json", "w") as f:
        json.dump(config, f, indent=2)
    return {"status": "success"}

@app.get("/api/clips")
async def get_clips():
    clips_dir = Path("clips")
    if not clips_dir.exists():
        return []
    
    try:
        clips = []
        for f in clips_dir.glob("*.mp4"):
            clips.append({
                "name": f.name,
                "path": str(f),
                "size": f.stat().st_size,
                "modified": f.stat().st_mtime
            })
        return sorted(clips, key=lambda x: x["modified"], reverse=True)
    except Exception as e:
        print(f"Error fetching clips: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/obs-videos")
async def list_obs_videos():
    if not os.path.exists(DEFAULT_OBS_PATH):
        return {"error": "OBS path not found", "path": DEFAULT_OBS_PATH}
    
    videos = [
        {"name": f, "path": os.path.join(DEFAULT_OBS_PATH, f), "modified": os.path.getmtime(os.path.join(DEFAULT_OBS_PATH, f))}
        for f in os.listdir(DEFAULT_OBS_PATH)
        if f.endswith((".mp4", ".mkv")) and os.path.isfile(os.path.join(DEFAULT_OBS_PATH, f))
    ]
    return sorted(videos, key=lambda x: x["modified"], reverse=True)

@app.post("/api/stop-process")
async def stop_process():
    global active_process
    if active_process:
        try:
            active_process.terminate()
            await active_process.wait()
            active_process = None
            await broadcast_log("Process terminated by user.")
            return {"status": "success", "message": "Process stopped"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    return {"status": "error", "message": "No active process"}

@app.post("/api/process")
async def start_process(request: ProcessRequest, background_tasks: BackgroundTasks):
    async def run_pipeline(req: ProcessRequest):
        global active_process
        python_exe = sys.executable 
        cmd = [python_exe, "main.py"]
        
        if req.video_path:
            cmd.extend(["--video-path", req.video_path])
        elif req.stream_input:
            cmd.append(req.stream_input)
            
        if req.use_obs: cmd.append("--use-obs")
        if req.skip_detection: cmd.append("--skip-detection")
        if req.skip_extraction: cmd.append("--skip-extraction")
        if req.vertical: cmd.append("--vertical")
        if req.upload: cmd.append("--upload")
        if req.lut:
            cmd.extend(["--lut", req.lut])
        
        await broadcast_log(f"Starting command: {' '.join(cmd)}")
        
        try:
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUNBUFFERED"] = "1"
            
            active_process = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=env
            )
            
            while True:
                line = await active_process.stdout.readline()
                if not line:
                    break
                decoded_line = line.decode('utf-8', errors='replace').strip()
                print(decoded_line)
                await broadcast_log(decoded_line)
                
            await active_process.wait()
            active_process = None
            await broadcast_log("Process completed.")
        except Exception as e:
            active_process = None
            error_msg = f"Error running pipeline: {str(e)}"
            print(error_msg)
            await broadcast_log(error_msg)

    background_tasks.add_task(run_pipeline, request)
    return {"status": "processing", "message": "Pipeline started in background"}

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    print(f"Global Error Handler caught: {exc}")
    import traceback
    traceback.print_exc()
    return HTTPException(status_code=500, detail=str(exc))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
import { NextRequest, NextResponse } from "next/server"
import { spawn } from "child_process"
import path from "path"

// In-memory job store (use Redis/DB in production)
const jobs = new Map<string, { status: string; logs: string[]; clips: any[]; error?: string }>()

export async function POST(req: NextRequest) {
  try {
    const body = await req.json()
    const { source, url, useObs, ocrBackend, useGpu, skipDetection, skipExtraction } = body

    const jobId = crypto.randomUUID()
    jobs.set(jobId, { status: "starting", logs: [], clips: [] })

    // Build Python command
    const projectRoot = path.resolve(process.cwd(), "..")
    const pythonCmd = "python"
    const args: string[] = [path.join(projectRoot, "main.py")]

    if (useObs) {
      args.push("--use-obs")
    } else if (url) {
      args.push(url)
    }

    if (ocrBackend) args.push("--ocr-backend", ocrBackend)
    if (!useGpu) args.push("--no-gpu")
    if (skipDetection) args.push("--skip-detection")
    if (skipExtraction) args.push("--skip-extraction")

    const job = jobs.get(jobId)!
    job.status = "running"
    job.logs.push(`> ${pythonCmd} ${args.join(" ")}`)

    const child = spawn(pythonCmd, args, {
      cwd: projectRoot,
      env: { ...process.env, PYTHONIOENCODING: "utf-8" },
    })

    child.stdout.on("data", (data) => {
      const lines = data.toString().split("\n").filter(Boolean)
      lines.forEach((line: string) => {
        job.logs.push(line)
        // Detect clips from log output
        if (line.includes("kill_") && line.includes(".mp4")) {
          const match = line.match(/kill_\d+_\d+\.\d+s\.mp4/)
          if (match) {
            job.clips.push({
              filename: match[0],
              timestamp: Date.now(),
            })
          }
        }
      })
    })

    child.stderr.on("data", (data) => {
      job.logs.push(`[stderr] ${data.toString().trim()}`)
    })

    child.on("close", (code) => {
      job.status = code === 0 ? "completed" : "failed"
      if (code !== 0) {
        job.error = `Process exited with code ${code}`
      }
    })

    child.on("error", (err) => {
      job.status = "failed"
      job.error = err.message
    })

    return NextResponse.json({ jobId, status: "started" })
  } catch (error) {
    return NextResponse.json(
      { error: "Failed to start process" },
      { status: 500 }
    )
  }
}

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url)
  const jobId = searchParams.get("jobId")

  if (!jobId || !jobs.has(jobId)) {
    return NextResponse.json({ error: "Job not found" }, { status: 404 })
  }

  const job = jobs.get(jobId)!
  return NextResponse.json(job)
}

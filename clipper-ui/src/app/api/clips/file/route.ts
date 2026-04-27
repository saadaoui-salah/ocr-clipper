import { NextRequest, NextResponse } from "next/server"
import fs from "fs"
import path from "path"

export async function GET(req: NextRequest) {
  try {
    const { searchParams } = new URL(req.url)
    const filePath = searchParams.get("path")

    if (!filePath) {
      return NextResponse.json({ error: "No path provided" }, { status: 400 })
    }

    // Security: ensure path is within project
    const resolvedPath = path.resolve(filePath)
    const projectRoot = path.resolve(process.cwd(), "..")
    if (!resolvedPath.startsWith(projectRoot)) {
      return NextResponse.json({ error: "Invalid path" }, { status: 403 })
    }

    if (!fs.existsSync(resolvedPath)) {
      return NextResponse.json({ error: "File not found" }, { status: 404 })
    }

    const stat = fs.statSync(resolvedPath)
    const file = fs.readFileSync(resolvedPath)

    return new NextResponse(file, {
      headers: {
        "Content-Type": "video/mp4",
        "Content-Length": stat.size.toString(),
        "Content-Disposition": `inline; filename="${path.basename(resolvedPath)}"`,
      },
    })
  } catch (error) {
    return NextResponse.json(
      { error: "Failed to serve file" },
      { status: 500 }
    )
  }
}

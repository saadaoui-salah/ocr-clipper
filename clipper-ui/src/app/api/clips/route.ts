import { NextResponse } from 'next/server'
import fs from 'fs/promises'
import path from 'path'

export async function GET() {
  try {
    const clipsDir = path.join(process.cwd(), '..', 'clips')
    const files = await fs.readdir(clipsDir)
    const clips = files.filter(f => f.endsWith('.mp4')).map(filename => ({
      name: filename,
      path: `/clips/${filename}`,
      size: 0,
      created: new Date()
    }))
    
    return NextResponse.json(clips)
  } catch (error) {
    return NextResponse.json([])
  }
}

export async function DELETE(request: Request) {
  try {
    const { clips } = await request.json()
    const clipsDir = path.join(process.cwd(), '..', 'clips')
    
    for (const clipName of clips) {
      try {
        await fs.unlink(path.join(clipsDir, clipName))
      } catch (e) {
        console.error('Failed to delete clip:', clipName, e)
      }
    }
    
    return NextResponse.json({ success: true, deleted: clips.length })
  } catch (error) {
    return NextResponse.json({ error: 'Failed to delete clips' }, { status: 500 })
  }
}
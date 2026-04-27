import { NextResponse } from 'next/server'
import fs from 'fs/promises'
import path from 'path'

// Correct path: go up one level from .next/server to project root
const CONFIG_PATH = path.join(process.cwd(), '..', 'clipper_config.json')

export async function GET() {
  try {
    console.log('Loading config from:', CONFIG_PATH)
    
    // First try direct path
    let configContent
    try {
      configContent = await fs.readFile(CONFIG_PATH, 'utf-8')
    } catch {
      // Fallback to process root
      const fallbackPath = path.join(process.cwd(), 'clipper_config.json')
      configContent = await fs.readFile(fallbackPath, 'utf-8')
    }
    
    const config = JSON.parse(configContent)
    
    // Always return defaults
    return NextResponse.json({
      ocr: {
        backend: config.ocr?.backend || "easyocr",
        useGpu: config.ocr?.useGpu ?? true,
        gpuDevice: config.ocr?.gpuDevice ?? 0,
        confidenceThreshold: config.ocr?.confidenceThreshold ?? 0.7,
        scanInterval: config.ocr?.scanInterval ?? 1,
        preKillBuffer: config.ocr?.preKillBuffer ?? 5,
        postKillBuffer: config.ocr?.postKillBuffer ?? 3,
        debugMode: config.ocr?.debugMode ?? false,
        killfeedRegion: config.ocr?.killfeedRegion || { top: 60, right: 95, bottom: 90, left: 70 },
        minKillScore: config.ocr?.minKillScore ?? 0.8,
        timeBeforeKill: config.ocr?.timeBeforeKill ?? 10,
        timeAfterKill: config.ocr?.timeAfterKill ?? 3,
        detectionFps: config.ocr?.detectionFps ?? 30,
        frameBatch: config.ocr?.frameBatch ?? 100
      },
      processing: config.processing || { chunkSize: 60, maxParallelChunks: 2, outputFormat: "mp4", outputQuality: 23 },
      paths: config.paths || { downloads: "./downloads", clips: "./clips", debug: "./debug_ocr" },
      sequencePatterns: config.sequencePatterns || {},
      detectionZones: config.detectionZones || {}
    })
  } catch (error) {
    console.error('Config read error:', error)
    // Return default config even if file not found
    return NextResponse.json({
      ocr: {
        backend: "easyocr",
        useGpu: true,
        gpuDevice: 0,
        confidenceThreshold: 0.7,
        scanInterval: 1,
        preKillBuffer: 5,
        postKillBuffer: 3,
        debugMode: false,
        killfeedRegion: { top: 60, right: 95, bottom: 90, left: 70 },
        minKillScore: 0.8,
        timeBeforeKill: 10,
        timeAfterKill: 3,
        detectionFps: 30,
        frameBatch: 100
      },
      processing: { chunkSize: 60, maxParallelChunks: 2, outputFormat: "mp4", outputQuality: 23 },
      paths: { downloads: "./downloads", clips: "./clips", debug: "./debug_ocr" },
      sequencePatterns: {},
      detectionZones: {}
    })
  }
}

export async function POST(request: Request) {
  try {
    const newConfig = await request.json()
    
    await fs.writeFile(CONFIG_PATH, JSON.stringify(newConfig, null, 2))
    
    return NextResponse.json({ success: true, message: 'Configuration saved successfully' })
  } catch (error) {
    console.error('Config write error:', error)
    return NextResponse.json({ error: 'Failed to save config' }, { status: 500 })
  }
}
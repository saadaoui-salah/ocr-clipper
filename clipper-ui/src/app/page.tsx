"use client"
import { useState, useEffect, useRef, useCallback } from "react"
import {
  Play,
  Pause,
  Square,
  Terminal,
  Film,
  Crosshair,
  Settings,
  ChevronDown,
  ChevronUp,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Video,
  MonitorDown,
  HardDrive,
  Cpu,
  Eye,
  Download,
  Trash2,
  RefreshCw,
  Zap,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { Separator } from "@/components/ui/separator"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

interface Clip {
  filename: string
  path: string
  size: number
  created: Date
  url: string
}

interface JobStatus {
  status: string
  logs: string[]
  clips: any[]
  error?: string
}

export default function Home() {
  const [source, setSource] = useState<"url" | "obs" | "local">("url")
  const [url, setUrl] = useState("")
  const [ocrBackend, setOcrBackend] = useState("easyocr")
  const [useGpu, setUseGpu] = useState(true)
  const [skipDetection, setSkipDetection] = useState(false)
  const [skipExtraction, setSkipExtraction] = useState(false)

  const [jobId, setJobId] = useState<string | null>(null)
  const [jobStatus, setJobStatus] = useState<JobStatus | null>(null)
  const [isPolling, setIsPolling] = useState(false)

  const [clips, setClips] = useState<Clip[]>([])
  const [clipsLoading, setClipsLoading] = useState(false)
  const [selectedClips, setSelectedClips] = useState<Set<string>>(new Set())
  const [deletingClips, setDeletingClips] = useState(false)

  const [logsExpanded, setLogsExpanded] = useState(true)
  const logsEndRef = useRef<HTMLDivElement>(null)
  const logsContainerRef = useRef<HTMLDivElement>(null)

  // Auto-scroll logs
  useEffect(() => {
    if (logsEndRef.current && logsContainerRef.current) {
      logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight
    }
  }, [jobStatus?.logs])

  // Poll job status
  useEffect(() => {
    if (!jobId || !isPolling) return

    const interval = setInterval(async () => {
      try {
        const res = await fetch(`/api/process?jobId=${jobId}`)
        const data = await res.json()
        setJobStatus(data)

        if (data.status === "completed" || data.status === "failed") {
          setIsPolling(false)
          fetchClips()
        }
      } catch {
        // ignore poll errors
      }
    }, 1000)

    return () => clearInterval(interval)
  }, [jobId, isPolling])

  const fetchClips = useCallback(async () => {
    setClipsLoading(true)
    try {
      const res = await fetch("/api/clips")
      const data = await res.json()
      if (Array.isArray(data)) {
        setClips(data)
        setSelectedClips(new Set())
      }
    } catch {
      // ignore
    } finally {
      setClipsLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchClips()
  }, [fetchClips])

  const deleteClips = async (clipNames: string[]) => {
    if (clipNames.length === 0) return
    setDeletingClips(true)

    try {
      const res = await fetch("/api/clips", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clips: clipNames }),
      })

      if (res.ok) {
        setClips((prev) => prev.filter((clip) => !clipNames.includes(clip.filename)))
        setSelectedClips((prev) => {
          const next = new Set(prev)
          clipNames.forEach((name) => next.delete(name))
          return next
        })
      }
    } catch {
      // ignore delete failure
    } finally {
      setDeletingClips(false)
    }
  }

  const deleteSelectedClips = async () => {
    await deleteClips(Array.from(selectedClips))
  }

  const deleteClip = async (clipName: string) => {
    await deleteClips([clipName])
  }

  const toggleClipSelection = (clipName: string) => {
    setSelectedClips((prev) => {
      const next = new Set(prev)
      if (next.has(clipName)) {
        next.delete(clipName)
      } else {
        next.add(clipName)
      }
      return next
    })
  }

  const selectAllClips = () => {
    setSelectedClips((prev) => {
      if (prev.size === clips.length) {
        return new Set()
      }
      return new Set(clips.map((clip) => clip.filename))
    })
  }

  const startProcess = async () => {
    setJobStatus({ status: "starting", logs: ["Initializing..."], clips: [] })
    setIsPolling(true)

    try {
      const res = await fetch("/api/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source,
          url: source === "url" ? url : undefined,
          useObs: source === "obs",
          ocrBackend,
          useGpu,
          skipDetection,
          skipExtraction,
        }),
      })
      const data = await res.json()
      if (data.jobId) {
        setJobId(data.jobId)
      } else {
        setJobStatus({ status: "failed", logs: ["Failed to start job"], clips: [] })
        setIsPolling(false)
      }
    } catch (err) {
      setJobStatus({ status: "failed", logs: ["Network error"], clips: [], error: String(err) })
      setIsPolling(false)
    }
  }

  const stopProcess = () => {
    setIsPolling(false)
    setJobStatus((prev) => (prev ? { ...prev, status: "stopped" } : null))
  }

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return "0 B"
    const k = 1024
    const sizes = ["B", "KB", "MB", "GB"]
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i]
  }

  const isRunning = isPolling && jobStatus?.status === "running"
  const isCompleted = jobStatus?.status === "completed"
  const isFailed = jobStatus?.status === "failed"

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="sticky top-0 z-50 border-b border-border/50 bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10">
              <Crosshair className="h-5 w-5 text-primary" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight">Clipper AI</h1>
              <p className="text-[11px] text-muted-foreground -mt-0.5">Kill Detection & Clip Extraction</p>
            </div>
          </div>
           <div className="flex items-center gap-2">
             <Button variant="ghost" size="sm" className="gap-2 h-8" asChild>
               <a href="/config">
                 <Settings className="h-4 w-4" />
                 OCR Config
               </a>
             </Button>
             <Badge variant="outline" className="gap-1.5 font-mono text-xs">
               <div className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
               Local
             </Badge>
           </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <div className="grid gap-8 lg:grid-cols-3">
          {/* Left Column - Controls */}
          <div className="lg:col-span-2 space-y-6">
            {/* Source Selection */}
            <Card className="border-border/60">
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Video className="h-4 w-4 text-muted-foreground" />
                  Video Source
                </CardTitle>
                <CardDescription>
                  Choose how to provide the video for processing
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Tabs value={source} onValueChange={(v) => setSource(v as any)} className="w-full">
                  <TabsList className="grid w-full grid-cols-3">
                    <TabsTrigger value="url" className="gap-2">
                      <MonitorDown className="h-3.5 w-3.5" />
                      Twitch URL
                    </TabsTrigger>
                    <TabsTrigger value="obs" className="gap-2">
                      <HardDrive className="h-3.5 w-3.5" />
                      OBS Folder
                    </TabsTrigger>
                    <TabsTrigger value="local" className="gap-2">
                      <Film className="h-3.5 w-3.5" />
                      Local File
                    </TabsTrigger>
                  </TabsList>

                  <TabsContent value="url" className="mt-4">
                    <div className="space-y-2">
                      <Label htmlFor="url">Twitch VOD URL</Label>
                      <Input
                        id="url"
                        placeholder="https://twitch.tv/videos/..."
                        value={url}
                        onChange={(e) => setUrl(e.target.value)}
                        className="h-10"
                      />
                      <p className="text-xs text-muted-foreground">
                        Paste a Twitch VOD URL to download and process
                      </p>
                    </div>
                  </TabsContent>

                  <TabsContent value="obs" className="mt-4">
                    <div className="rounded-lg border border-border/60 bg-muted/30 p-4">
                      <p className="text-sm text-muted-foreground">
                        Will scan your OBS output folder for the latest recording and process it automatically.
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        Folder: <code className="rounded bg-muted px-1 py-0.5">C:\Users\info\Videos</code>
                      </p>
                    </div>
                  </TabsContent>

                  <TabsContent value="local" className="mt-4">
                    <div className="space-y-2">
                      <Label htmlFor="local">Local Video Path</Label>
                      <Input
                        id="local"
                        placeholder="C:\path\to\video.mp4"
                        value={url}
                        onChange={(e) => setUrl(e.target.value)}
                        className="h-10"
                      />
                      <p className="text-xs text-muted-foreground">
                        Full path to a local video file
                      </p>
                    </div>
                  </TabsContent>
                </Tabs>
              </CardContent>
            </Card>

            {/* Settings */}
            <Card className="border-border/60">
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Settings className="h-4 w-4 text-muted-foreground" />
                  Processing Settings
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid gap-6 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="ocr">OCR Backend</Label>
                    <Select value={ocrBackend} onValueChange={setOcrBackend}>
                      <SelectTrigger id="ocr" className="h-10">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="easyocr">EasyOCR (Recommended)</SelectItem>
                        <SelectItem value="tesseract">Tesseract OCR</SelectItem>
                      </SelectContent>
                    </Select>
                    <p className="text-xs text-muted-foreground">
                      Engine used for killfeed text detection
                    </p>
                  </div>

                  <div className="space-y-4">
                    <div className="flex items-center justify-between rounded-lg border border-border/60 p-3">
                      <div className="flex items-center gap-3">
                        <Cpu className="h-4 w-4 text-muted-foreground" />
                        <div>
                          <p className="text-sm font-medium">Use GPU</p>
                          <p className="text-xs text-muted-foreground">Faster processing</p>
                        </div>
                      </div>
                      <Switch checked={useGpu} onCheckedChange={setUseGpu} />
                    </div>
                  </div>

                  <div className="flex items-center justify-between rounded-lg border border-border/60 p-3">
                    <div className="flex items-center gap-3">
                      <Eye className="h-4 w-4 text-muted-foreground" />
                      <div>
                        <p className="text-sm font-medium">Skip Detection</p>
                        <p className="text-xs text-muted-foreground">Only download/chunk</p>
                      </div>
                    </div>
                    <Switch checked={skipDetection} onCheckedChange={setSkipDetection} />
                  </div>

                  <div className="flex items-center justify-between rounded-lg border border-border/60 p-3">
                    <div className="flex items-center gap-3">
                      <Film className="h-4 w-4 text-muted-foreground" />
                      <div>
                        <p className="text-sm font-medium">Skip Extraction</p>
                        <p className="text-xs text-muted-foreground">Detect but don't clip</p>
                      </div>
                    </div>
                    <Switch checked={skipExtraction} onCheckedChange={setSkipExtraction} />
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* Action Bar */}
            <div className="flex items-center gap-3">
              <Button
                size="lg"
                onClick={startProcess}
                disabled={isRunning || (source === "url" && !url) || (source === "local" && !url)}
                className="gap-2 px-8"
              >
                {isRunning ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Zap className="h-4 w-4" />
                    Start Processing
                  </>
                )}
              </Button>

              {isRunning && (
                <Button variant="destructive" size="lg" onClick={stopProcess} className="gap-2">
                  <Square className="h-4 w-4" />
                  Stop
                </Button>
              )}

              {isCompleted && (
                <Badge variant="success" className="gap-1.5 h-10 px-4">
                  <CheckCircle2 className="h-4 w-4" />
                  Completed
                </Badge>
              )}

              {isFailed && (
                <Badge variant="destructive" className="gap-1.5 h-10 px-4">
                  <AlertCircle className="h-4 w-4" />
                  Failed
                </Badge>
              )}
            </div>

            {/* Logs Panel */}
            {(jobStatus || isRunning) && (
              <Card className="border-border/60 animate-fade-in">
                <CardHeader
                  className="pb-3 cursor-pointer"
                  onClick={() => setLogsExpanded(!logsExpanded)}
                >
                  <div className="flex items-center justify-between">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Terminal className="h-4 w-4 text-muted-foreground" />
                      Live Logs
                      {isRunning && (
                        <Badge variant="outline" className="gap-1.5 animate-pulse">
                          <div className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                          Live
                        </Badge>
                      )}
                    </CardTitle>
                    {logsExpanded ? (
                      <ChevronUp className="h-4 w-4 text-muted-foreground" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-muted-foreground" />
                    )}
                  </div>
                </CardHeader>
                {logsExpanded && (
                  <CardContent>
                    <div
                      ref={logsContainerRef}
                      className="h-80 overflow-auto rounded-lg border border-border/60 bg-muted/30 p-4 font-mono text-xs"
                    >
                      {jobStatus?.logs.length === 0 ? (
                        <p className="text-muted-foreground">Waiting to start...</p>
                      ) : (
                        jobStatus?.logs.map((log, i) => (
                          <div
                            key={i}
                            className={`animate-slide-in py-0.5 ${
                              log.includes("ERROR") || log.includes("error")
                                ? "text-red-400"
                                : log.includes("WARNING") || log.includes("warn")
                                ? "text-amber-400"
                                : log.includes("Successfully") || log.includes("complete")
                                ? "text-emerald-400"
                                : "text-muted-foreground"
                            }`}
                          >
                            {log}
                          </div>
                        ))
                      )}
                      <div ref={logsEndRef} />
                    </div>
                  </CardContent>
                )}
              </Card>
            )}
          </div>

          {/* Right Column - Clips Gallery */}
          <div className="space-y-6">
            <Card className="border-border/60">
              <CardHeader className="pb-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Film className="h-4 w-4 text-muted-foreground" />
                      Extracted Clips
                    </CardTitle>
                    <CardDescription>
                      {clips.length} clip{clips.length !== 1 ? "s" : ""} available
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedClips.size > 0 && (
                      <Button
                        variant="destructive"
                        size="sm"
                        onClick={deleteSelectedClips}
                        disabled={deletingClips}
                      >
                        <Trash2 className="mr-2 h-4 w-4" />
                        {deletingClips ? "Deleting" : `Delete (${selectedClips.size})`}
                      </Button>
                    )}
                    <Button variant="outline" size="sm" onClick={selectAllClips}>
                      {selectedClips.size === clips.length ? "Deselect All" : "Select All"}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      onClick={fetchClips}
                      disabled={clipsLoading}
                    >
                      <RefreshCw className={`h-4 w-4 ${clipsLoading ? "animate-spin" : ""}`} />
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                {clipsLoading ? (
                  <div className="flex h-32 items-center justify-center">
                    <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                  </div>
                ) : clips.length === 0 ? (
                  <div className="flex h-32 flex-col items-center justify-center rounded-lg border border-dashed border-border/60 text-muted-foreground">
                    <Film className="mb-2 h-8 w-8 opacity-50" />
                    <p className="text-sm">No clips yet</p>
                    <p className="text-xs">Start processing to extract clips</p>
                  </div>
                ) : (
                  <div className="space-y-3 max-h-[600px] overflow-auto pr-1">
                    {clips.map((clip, i) => (
                      <div
                        key={i}
                        className="group relative overflow-hidden rounded-lg border border-border/60 bg-muted/20 transition-colors hover:bg-muted/40"
                      >
                        <div className="flex items-start gap-3 p-3">
                          <label className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              className="clip-checkbox h-4 w-4 rounded border-border text-primary focus:ring-primary"
                              checked={selectedClips.has(clip.filename)}
                              onChange={() => toggleClipSelection(clip.filename)}
                            />
                          </label>
                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-primary/10">
                            <Play className="h-4 w-4 text-primary" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-medium">
                              {clip.filename}
                            </p>
                            <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                              <span>{formatBytes(clip.size)}</span>
                              <span>·</span>
                              <span>
                                {new Date(clip.created).toLocaleDateString()}
                              </span>
                            </div>
                          </div>
                          <div className="flex items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7"
                              asChild
                            >
                              <a href={clip.url} target="_blank" rel="noopener noreferrer">
                                <Eye className="h-3.5 w-3.5" />
                              </a>
                            </Button>
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7"
                              asChild
                            >
                              <a href={clip.url} download={clip.filename}>
                                <Download className="h-3.5 w-3.5" />
                              </a>
                            </Button>
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7 text-destructive"
                              onClick={() => deleteClip(clip.filename)}
                              disabled={deletingClips}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Stats Card */}
            <Card className="border-border/60">
              <CardHeader className="pb-4">
                <CardTitle className="text-base">Pipeline Stats</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">Status</span>
                  <Badge
                    variant={
                      isRunning
                        ? "default"
                        : isCompleted
                        ? "success"
                        : isFailed
                        ? "destructive"
                        : "secondary"
                    }
                  >
                    {jobStatus?.status || "idle"}
                  </Badge>
                </div>
                <Separator />
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">OCR Backend</span>
                  <span className="text-sm font-mono">{ocrBackend}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">GPU</span>
                  <span className="text-sm">{useGpu ? "Enabled" : "CPU Only"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">Clips Found</span>
                  <span className="text-sm font-medium">{jobStatus?.clips.length || 0}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-muted-foreground">Log Lines</span>
                  <span className="text-sm font-medium">{jobStatus?.logs.length || 0}</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </main>
    </div>
  )
}

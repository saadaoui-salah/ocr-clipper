"use client"
import { useState, useEffect, useRef } from "react"
import { Settings, Video, Save, RefreshCw, Eye, Sliders, Crosshair, Monitor, HardDrive, List } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Separator } from "@/components/ui/separator"
import { Badge } from "@/components/ui/badge"

interface SequencePattern {
  keywords: string[]
  minConf: number
  zone: string
  scoreWeight: number
  expanded?: boolean
}

interface ClipperConfig {
  ocr: {
    backend: string
    useGpu: boolean
    gpuDevice: number
    confidenceThreshold: number
    scanInterval: number
    preKillBuffer: number
    postKillBuffer: number
    debugMode: boolean
    killfeedRegion: {
      top: number
      right: number
      bottom: number
      left: number
    }
    minKillScore: number
    timeBeforeKill: number
    timeAfterKill: number
    detectionFps: number
    frameBatch: number
  }
  processing: {
    chunkSize: number
    maxParallelChunks: number
    outputFormat: string
    outputQuality: number
  }
  paths: {
    downloads: string
    clips: string
    debug: string
  }
  sequencePatterns: Record<string, SequencePattern>
}

export default function ConfigPage() {
  const [config, setConfig] = useState<ClipperConfig | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saveMessage, setSaveMessage] = useState<{ type: 'success' | 'error', text: string } | null>(null)
  const [previewVideo, setPreviewVideo] = useState<string | null>(null)
  const [isClient, setIsClient] = useState(false)
  const [clips, setClips] = useState<{name: string, path: string}[]>([])
  const [selectedClips, setSelectedClips] = useState<Set<string>>(new Set())
  const [deletingClips, setDeletingClips] = useState(false)
  const videoRef = useRef<HTMLVideoElement>(null)

  useEffect(() => {
    setIsClient(true)
    loadConfig()
    loadClips()
  }, [])

  const loadClips = async () => {
    try {
      const res = await fetch('/api/clips')
      const data = await res.json()
      setClips(data)
    } catch (err) {
      // Fallback to default clips
      setClips([
        { name: 'kill_183_221.mp4', path: '/clips/kill_183_221.mp4' },
        { name: 'kill_197_223.mp4', path: '/clips/kill_197_223.mp4' },
        { name: 'vertical_final.mp4', path: '/clips/vertical_final.mp4' }
      ])
    }
  }

  const toggleClipSelection = (clipName: string) => {
    const newSelected = new Set(selectedClips)
    if (newSelected.has(clipName)) {
      newSelected.delete(clipName)
    } else {
      newSelected.add(clipName)
    }
    setSelectedClips(newSelected)
  }

  const deleteSelectedClips = async () => {
    if (selectedClips.size === 0) return
    
    setDeletingClips(true)
    try {
      await fetch('/api/clips', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clips: Array.from(selectedClips) })
      })
      
      setClips(prev => prev.filter(c => !selectedClips.has(c.name)))
      setSelectedClips(new Set())
      
      if (previewVideo && selectedClips.has(previewVideo.split('/').pop() || '')) {
        setPreviewVideo(null)
      }
    } finally {
      setDeletingClips(false)
    }
  }

  const selectAllClips = () => {
    if (selectedClips.size === clips.length) {
      setSelectedClips(new Set())
    } else {
      setSelectedClips(new Set(clips.map(c => c.name)))
    }
  }

  const loadConfig = async () => {
    setLoading(true)
    try {
      const res = await fetch('/api/config/ocr')
      const data = await res.json()
      setConfig(data)
    } catch (err) {
      console.error('Failed to load config:', err)
    } finally {
      setLoading(false)
    }
  }

  const saveConfig = async () => {
    if (!config) return
    
    setSaving(true)
    setSaveMessage(null)
    
    try {
      const res = await fetch('/api/config/ocr', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config)
      })
      
      if (res.ok) {
        setSaveMessage({ type: 'success', text: 'Configuration saved successfully' })
        setTimeout(() => setSaveMessage(null), 3000)
      } else {
        setSaveMessage({ type: 'error', text: 'Failed to save configuration' })
      }
    } catch (err) {
      setSaveMessage({ type: 'error', text: 'Network error' })
    } finally {
      setSaving(false)
    }
  }

  const updateOcrConfig = (key: keyof ClipperConfig['ocr'], value: any) => {
    if (!config) return
    setConfig({ ...config, ocr: { ...config.ocr, [key]: value } })
  }

  const updateProcessingConfig = (key: keyof ClipperConfig['processing'], value: any) => {
    if (!config) return
    setConfig({ ...config, processing: { ...config.processing, [key]: value } })
  }

  const updateRegion = (key: string, value: number) => {
    if (!config) return
    setConfig({
      ...config,
      ocr: {
        ...config.ocr,
        killfeedRegion: {
          ...config.ocr.killfeedRegion,
          [key]: value
        }
      }
    })
  }

  const updateSequencePattern = (patternKey: string, field: string, value: any) => {
    if (!config) return
    setConfig({
      ...config,
      sequencePatterns: {
        ...config.sequencePatterns,
        [patternKey]: {
          ...config.sequencePatterns[patternKey],
          [field]: value
        }
      }
    })
  }
  // Render nothing on server, wait for client
  if (!isClient || loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <RefreshCw className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    )
  }
  // Now we are definitely on client
  if (!config || !config.ocr) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <RefreshCw className="h-8 w-8 animate-spin text-muted-foreground mx-auto mb-4" />
          <p className="text-muted-foreground">Loading configuration...</p>
          <Button variant="default" className="mt-4" onClick={loadConfig}>
            Retry Load
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-50 border-b border-border/50 bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10">
              <Settings className="h-5 w-5 text-primary" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight">OCR Configuration</h1>
              <p className="text-[11px] text-muted-foreground -mt-0.5">Kill Detection Model Settings</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" onClick={loadConfig} className="gap-2">
              <RefreshCw className="h-4 w-4" />
              Refresh
            </Button>
            <Button onClick={saveConfig} disabled={saving} className="gap-2">
              {saving ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save Changes
            </Button>
            <Button variant="ghost" size="sm" className="gap-2 h-8" asChild>
              <a href="/">Back to Dashboard</a>
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        {saveMessage && (
          <div className={`mb-6 p-4 rounded-lg border ${saveMessage.type === 'success' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-800'}`}>
            {saveMessage.text}
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          {/* Left Column - Settings */}
          <div className="space-y-6">
            <Tabs defaultValue="detection">
              <TabsList className="grid w-full grid-cols-5">
                <TabsTrigger value="detection" className="gap-2">
                  <Sliders className="h-3.5 w-3.5" />
                  Detection
                </TabsTrigger>
                <TabsTrigger value="ocr" className="gap-2">
                  <Eye className="h-3.5 w-3.5" />
                  OCR Engine
                </TabsTrigger>
                <TabsTrigger value="patterns" className="gap-2">
                  <List className="h-3.5 w-3.5" />
                  Patterns
                </TabsTrigger>
                <TabsTrigger value="processing" className="gap-2">
                  <HardDrive className="h-3.5 w-3.5" />
                  Processing
                </TabsTrigger>
                <TabsTrigger value="region" className="gap-2">
                  <Crosshair className="h-3.5 w-3.5" />
                  Killfeed Region
                </TabsTrigger>
              </TabsList>

              <TabsContent value="detection" className="mt-6 space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Detection Parameters</CardTitle>
                    <CardDescription>Configure how kills are detected in the video</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <div className="space-y-2">
                      <Label htmlFor="confidence">Confidence Threshold</Label>
                      <Input
                        id="confidence"
                        type="number"
                        min={0.1}
                        max={1.0}
                        step={0.05}
                        value={config.ocr.confidenceThreshold}
                        onChange={(e) => updateOcrConfig('confidenceThreshold', parseFloat(e.target.value))}
                      />
                      <p className="text-xs text-muted-foreground">Minimum confidence level required to detect a kill</p>
                    </div>

                    <Separator />

                    <div className="space-y-2">
                      <Label htmlFor="score">Minimum Kill Score</Label>
                      <Input
                        id="score"
                        type="number"
                        min={0.1}
                        max={1.0}
                        step={0.05}
                        value={config.ocr.minKillScore}
                        onChange={(e) => updateOcrConfig('minKillScore', parseFloat(e.target.value))}
                      />
                      <p className="text-xs text-muted-foreground">Minimum combined score to confirm kill event</p>
                    </div>

                    <Separator />

                    <div className="space-y-2">
                      <Label htmlFor="scan">Scan Interval (seconds)</Label>
                      <Input
                        id="scan"
                        type="number"
                        min={0.25}
                        max={5}
                        step={0.25}
                        value={config.ocr.scanInterval}
                        onChange={(e) => updateOcrConfig('scanInterval', parseFloat(e.target.value))}
                      />
                      <p className="text-xs text-muted-foreground">How often to scan video frames for kills</p>
                    </div>

                    <Separator />

                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label htmlFor="prebuffer">Before Kill Buffer (seconds)</Label>
                        <Input
                          id="prebuffer"
                          type="number"
                          value={config.ocr.timeBeforeKill}
                          onChange={(e) => updateOcrConfig('timeBeforeKill', parseInt(e.target.value))}
                        />
                        <p className="text-xs text-muted-foreground">Seconds to include before kill event</p>
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="postbuffer">After Kill Buffer (seconds)</Label>
                        <Input
                          id="postbuffer"
                          type="number"
                          value={config.ocr.timeAfterKill}
                          onChange={(e) => updateOcrConfig('timeAfterKill', parseInt(e.target.value))}
                        />
                        <p className="text-xs text-muted-foreground">Seconds to include after kill event</p>
                      </div>
                    </div>

                    <Separator />

                    <div className="flex items-center justify-between rounded-lg border border-border/60 p-3">
                      <div className="flex items-center gap-3">
                        <Monitor className="h-4 w-4 text-muted-foreground" />
                        <div>
                          <p className="text-sm font-medium">Debug Mode</p>
                          <p className="text-xs text-muted-foreground">Save detection frames for debugging</p>
                        </div>
                      </div>
                      <Switch checked={config.ocr.debugMode} onCheckedChange={(v) => updateOcrConfig('debugMode', v)} />
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="ocr" className="mt-6 space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>OCR Engine Settings</CardTitle>
                    <CardDescription>Configure the Optical Character Recognition engine</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <div className="space-y-2">
                      <Label htmlFor="backend">OCR Backend</Label>
                      <Select value={config.ocr.backend} onValueChange={(v) => updateOcrConfig('backend', v)}>
                        <SelectTrigger id="backend">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="easyocr">EasyOCR (Recommended)</SelectItem>
                          <SelectItem value="tesseract">Tesseract OCR</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <Separator />

                    <div className="flex items-center justify-between rounded-lg border border-border/60 p-3">
                      <div className="flex items-center gap-3">
                        <Monitor className="h-4 w-4 text-muted-foreground" />
                        <div>
                          <p className="text-sm font-medium">Use GPU Acceleration</p>
                          <p className="text-xs text-muted-foreground">Significantly faster processing</p>
                        </div>
                      </div>
                      <Switch checked={config.ocr.useGpu} onCheckedChange={(v) => updateOcrConfig('useGpu', v)} />
                    </div>

                    {config.ocr.useGpu && (
                      <div className="space-y-2">
                        <Label htmlFor="gpudevice">GPU Device Index</Label>
                        <Input
                          id="gpudevice"
                          type="number"
                          min={0}
                          value={config.ocr.gpuDevice}
                          onChange={(e) => updateOcrConfig('gpuDevice', parseInt(e.target.value))}
                        />
                        <p className="text-xs text-muted-foreground">GPU device to use for acceleration</p>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="patterns" className="mt-6 space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Kill Detection Patterns</CardTitle>
                    <CardDescription>Sequence patterns used to detect kill events</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    
                    {/* NEW PATTERN FORM AT TOP */}
                    <div className="p-4 rounded-lg border border-border/60 bg-muted/30 space-y-3">
                      <div className="flex items-center justify-between">
                        <Label className="font-medium">Create New Detection Pattern</Label>
                        <Button 
                          size="sm" 
                          onClick={() => {
                            const newKey = `pattern_${Date.now()}`
                            setConfig({
                              ...config,
                              sequencePatterns: {
                                ...config.sequencePatterns,
                                [newKey]: {
                                  keywords: ['new kill'],
                                  minConf: 0.5,
                                  zone: 'top_right',
                                  scoreWeight: 0.3,
                                  expanded: true
                                }
                              }
                            })
                          }}
                        >
                          + Add Pattern
                        </Button>
                      </div>
                    </div>

                    <Separator />

                    {/* EXISTING PATTERNS - COLLAPSIBLE */}
                    {Object.entries(config.sequencePatterns).map(([key, pattern]) => (
                      <div key={key} className="rounded-lg border border-border/60 overflow-hidden">
                        <div 
                          className="p-3 flex items-center justify-between cursor-pointer hover:bg-muted/30 transition-colors"
                          onClick={() => updateSequencePattern(key, 'expanded', !pattern.expanded)}
                        >
                          <div className="flex items-center gap-3">
                            <List className="h-4 w-4 text-muted-foreground" />
                            <span className="font-medium">{key}</span>
                            <Badge variant="secondary" className="text-xs">{pattern.zone}</Badge>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-muted-foreground">Score: {pattern.scoreWeight}</span>
                            {pattern.expanded ? '▼' : '►'}
                          </div>
                        </div>
                        
                        {pattern.expanded && (
                          <div className="p-4 border-t border-border/60 space-y-3">
                            <div className="grid grid-cols-2 gap-3">
                              <div className="space-y-1">
                                <Label>Detection Zone</Label>
                                <Input 
                                  value={pattern.zone}
                                  onChange={(e) => updateSequencePattern(key, 'zone', e.target.value)}
                                  placeholder="Zone name"
                                />
                              </div>
                              <div className="space-y-1">
                                <Label>Keywords</Label>
                                <Input 
                                  value={pattern.keywords.join(', ')}
                                  onChange={(e) => updateSequencePattern(key, 'keywords', e.target.value.split(',').map(s => s.trim()))}
                                />
                              </div>
                            </div>

                            <div className="grid grid-cols-2 gap-3">
                              <div className="space-y-1">
                                <Label htmlFor={`${key}-conf`}>Min Confidence</Label>
                                <Input
                                  id={`${key}-conf`}
                                  type="number"
                                  min={0.1}
                                  max={1.0}
                                  step={0.05}
                                  value={pattern.minConf}
                                  onChange={(e) => updateSequencePattern(key, 'minConf', parseFloat(e.target.value))}
                                />
                              </div>
                              <div className="space-y-1">
                                <Label htmlFor={`${key}-weight`}>Score Weight</Label>
                                <Input
                                  id={`${key}-weight`}
                                  type="number"
                                  min={0.1}
                                  max={1.0}
                                  step={0.05}
                                  value={pattern.scoreWeight}
                                  onChange={(e) => updateSequencePattern(key, 'scoreWeight', parseFloat(e.target.value))}
                                />
                              </div>
                            </div>

                            <div className="flex justify-end gap-2 pt-2">
                              <Button 
                                variant="destructive" 
                                size="sm"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  const { [key]: _, ...remaining } = config.sequencePatterns
                                  setConfig({
                                    ...config,
                                    sequencePatterns: remaining
                                  })
                                }}
                              >
                                Delete Pattern
                              </Button>
                              <Button 
                                size="sm"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  saveConfig();
                                }}
                              >
                                Save Changes
                              </Button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="processing" className="mt-6 space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Processing Settings</CardTitle>
                    <CardDescription>Video processing and output configuration</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label>Chunk Size (seconds)</Label>
                        <Input
                          type="number"
                          value={config.processing.chunkSize}
                          onChange={(e) => updateProcessingConfig('chunkSize', parseInt(e.target.value))}
                        />
                      </div>
                      <div className="space-y-2">
                        <Label>Max Parallel Chunks</Label>
                        <Input
                          type="number"
                          value={config.processing.maxParallelChunks}
                          onChange={(e) => updateProcessingConfig('maxParallelChunks', parseInt(e.target.value))}
                        />
                      </div>
                      <div className="space-y-2">
                        <Label>Output Format</Label>
                        <Input
                          value={config.processing.outputFormat}
                          onChange={(e) => updateProcessingConfig('outputFormat', e.target.value)}
                        />
                      </div>
                      <div className="space-y-2">
                        <Label>Output Quality (CRF)</Label>
                        <Input
                          type="number"
                          min={18}
                          max={28}
                          value={config.processing.outputQuality}
                          onChange={(e) => updateProcessingConfig('outputQuality', parseInt(e.target.value))}
                        />
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>

              <TabsContent value="region" className="mt-6 space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle>Killfeed Region</CardTitle>
                    <CardDescription>Define the screen region where killfeed appears</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <Label>Top Offset (%)</Label>
                        <Input type="number" min={0} max={100} value={config.ocr.killfeedRegion.top} onChange={(e) => updateRegion('top', parseInt(e.target.value))} />
                      </div>
                      <div className="space-y-2">
                        <Label>Right Offset (%)</Label>
                        <Input type="number" min={0} max={100} value={config.ocr.killfeedRegion.right} onChange={(e) => updateRegion('right', parseInt(e.target.value))} />
                      </div>
                      <div className="space-y-2">
                        <Label>Bottom Offset (%)</Label>
                        <Input type="number" min={0} max={100} value={config.ocr.killfeedRegion.bottom} onChange={(e) => updateRegion('bottom', parseInt(e.target.value))} />
                      </div>
                      <div className="space-y-2">
                        <Label>Left Offset (%)</Label>
                        <Input type="number" min={0} max={100} value={config.ocr.killfeedRegion.left} onChange={(e) => updateRegion('left', parseInt(e.target.value))} />
                      </div>
                    </div>

                    <div className="relative w-full aspect-video bg-muted rounded-lg border overflow-hidden">
                      <div 
                        className="absolute bg-red-500/20 border-2 border-red-500"
                        style={{
                          top: `${config.ocr.killfeedRegion.top}%`,
                          left: `${config.ocr.killfeedRegion.left}%`,
                          right: `${100 - config.ocr.killfeedRegion.right}%`,
                          bottom: `${100 - config.ocr.killfeedRegion.bottom}%`,
                        }}
                      >
                        <Badge variant="destructive" className="absolute top-2 left-2">Killfeed Region</Badge>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </TabsContent>
            </Tabs>
          </div>

          {/* Right Column - Video Preview */}
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Video className="h-4 w-4 text-muted-foreground" />
                  Video Preview
                </CardTitle>
                <CardDescription>Preview and test detection on sample clips</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="relative w-full aspect-video bg-black rounded-lg overflow-hidden">
                  {previewVideo ? (
                    <video
                      ref={videoRef}
                      src={previewVideo}
                      controls
                      className="w-full h-full object-contain"
                    />
                  ) : (
                    <div className="w-full h-full flex flex-col items-center justify-center text-muted-foreground">
                      <Video className="h-12 w-12 mb-2 opacity-50" />
                      <p className="text-sm">Select a clip to preview</p>
                    </div>
                  )}
                </div>

                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <Label>Generated Clips</Label>
                    <div className="flex items-center gap-2">
                      {selectedClips.size > 0 && (
                        <Button 
                          variant="destructive" 
                          size="sm"
                          onClick={deleteSelectedClips}
                          disabled={deletingClips}
                          className="gap-1"
                        >
                          {deletingClips ? 'Deleting...' : `Delete (${selectedClips.size})`}
                        </Button>
                      )}
                      <Button variant="ghost" size="sm" onClick={selectAllClips}>
                        {selectedClips.size === clips.length ? 'Deselect All' : 'Select All'}
                      </Button>
                    </div>
                  </div>
                  <div className="space-y-2 max-h-64 overflow-auto">
                    {clips.map((clip) => (
                      <div 
                        key={clip.name}
                        className={`p-3 rounded-lg border transition-colors cursor-pointer ${
                          selectedClips.has(clip.name) 
                            ? 'bg-primary/10 border-primary/30' 
                            : 'border-border/60 hover:bg-muted/40'
                        }`}
                        onClick={(e) => {
                          // Only toggle selection if not clicking on checkbox
                          if (!(e.target as HTMLElement).closest('.clip-checkbox')) {
                            setPreviewVideo(clip.path)
                          }
                        }}
                      >
                        <div className="flex items-center gap-3">
                          <input
                            type="checkbox"
                            className="clip-checkbox"
                            checked={selectedClips.has(clip.name)}
                            onChange={() => toggleClipSelection(clip.name)}
                            onClick={(e) => e.stopPropagation()}
                          />
                          <Video className="h-4 w-4 text-muted-foreground" />
                          <span className="text-sm flex-1">{clip.name}</span>
                        </div>
                      </div>
                    ))}
                    
                    {clips.length === 0 && (
                      <div className="p-6 text-center text-muted-foreground">
                        <Video className="h-8 w-8 mx-auto mb-2 opacity-50" />
                        <p className="text-sm">No clips generated yet</p>
                      </div>
                    )}
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Current Configuration</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">OCR Backend</span>
                  <span className="font-mono">{config.ocr.backend}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">GPU Acceleration</span>
                  <span>{config.ocr.useGpu ? 'Enabled' : 'Disabled'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Min Kill Score</span>
                  <span>{config.ocr.minKillScore}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Scan Interval</span>
                  <span>{config.ocr.scanInterval}s</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Detection Patterns</span>
                  <span>{Object.keys(config.sequencePatterns).length}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Debug Mode</span>
                  <span>{config.ocr.debugMode ? 'Active' : 'Off'}</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </main>
    </div>
  )
}
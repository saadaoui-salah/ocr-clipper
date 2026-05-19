"use client";

import { useState, useEffect, useRef } from "react";
import { Play, Settings, Film, Upload, CheckCircle, AlertCircle, Loader2, ExternalLink, Terminal as TerminalIcon, XCircle } from "lucide-react";
import axios from "axios";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import Link from "next/link";

const API_BASE = "/api";

export default function Dashboard() {
  const [streamInput, setStreamInput] = useState("");
  const [skipDetection, setSkipDetection] = useState(false);
  const [skipExtraction, setSkipExtraction] = useState(false);
  const [vertical, setVertical] = useState(true);
  const [upload, setUpload] = useState(false);
  const [lut, setLut] = useState("");
  const [useObs, setUseObs] = useState(false);
  const [longVideo, setLongVideo] = useState(false);
  
  const [status, setStatus] = useState<string | null>(null);
  const [clips, setClips] = useState<any[]>([]);
  const [luts, setLuts] = useState<string[]>([]);
  const [obsVideos, setObsVideos] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [lutsError, setLutsError] = useState(false);
  const [selectedObsVideo, setSelectedObsVideo] = useState("");
  const [logs, setLogs] = useState<string[]>([]);
  const [showTerminal, setShowTerminal] = useState(false);
  const [inputBuffer, setInputBuffer] = useState("");
  const [isWaitingForInput, setIsWaitingForInput] = useState(false);

  const terminalEndRef = useRef<HTMLDivElement>(null);

  const fetchObsVideos = async () => {
    try {
        const res = await axios.get(`${API_BASE}/obs-videos`);
        setObsVideos(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
        console.error("Failed to fetch OBS videos", err);
    }
  }

  const fetchClips = async () => {
    try {
      const res = await axios.get(`${API_BASE}/clips`);
      setClips(res.data);
    } catch (err) {
      console.error("Failed to fetch clips", err);
    }
  };

  const fetchLuts = async () => {
    try {
      const res = await axios.get(`${API_BASE}/luts`);
      setLuts(res.data);
      if (res.data.length > 0 && !lut) {
        setLut(res.data[0]);
      }
      setLutsError(false);
    } catch (err) {
      console.error("Failed to fetch luts", err);
      setLutsError(true);
    }
  };

  const ws = useRef<WebSocket | null>(null);

  useEffect(() => {
    fetchClips();
    fetchLuts();
    fetchObsVideos();
    const interval = setInterval(fetchClips, 5000);

    const wsUrl = `ws://${window.location.hostname}:8000/ws/logs`;
    ws.current = new WebSocket(wsUrl);
    
    ws.current.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setLogs(prev => {
            const newLogs = [...prev, data.message];
            return newLogs.slice(-100);
        });
        
        if (data.message && data.message.includes("Select video")) {
            setIsWaitingForInput(true);
        }
        setShowTerminal(true);
      } catch (e) {
        console.error("Error parsing WS log message:", e);
      }
    };

    return () => {
      clearInterval(interval);
      ws.current?.close();
    };
  }, []);

  const handleSendInput = async () => {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) {
        ws.current.send(inputBuffer);
        const inputLog = `> ${inputBuffer}`;
        setLogs(prev => [...prev.slice(-99), inputLog]);
        setInputBuffer("");
        setIsWaitingForInput(false);
    }
  };

  const formatLutName = (name: string) => {
    return name.replace(/^AIW_/, "").replace(/_/g, " ");
  };

  const handleProcess = async () => {
    setLoading(true);
    setStatus("Starting process...");
    setLogs([]);
    setShowTerminal(true);
    try {
      await axios.post(`${API_BASE}/process`, {
        stream_input: streamInput || null,
        video_path: useObs ? selectedObsVideo : null,
        skip_detection: skipDetection,
        skip_extraction: skipExtraction,
        vertical: vertical,
        upload: upload,
        lut: lut,
        use_obs: useObs,
        long_video: longVideo
      });
      setStatus("Processing in background...");
    } catch (err) {
      setStatus("Error starting process");
      console.error(err);
    }
    setLoading(false);
  };

  const handleStop = async () => {
    try {
        await axios.post(`${API_BASE}/stop-process`);
        setStatus(null);
    } catch (err) {
        console.error("Failed to stop process", err);
    }
  };

  const renderLogLine = (log: string, i: number) => {
    let colorClass = "text-zinc-300";
    if (log.startsWith(">")) colorClass = "text-blue-400 font-bold";
    else if (log.toLowerCase().includes("error") || log.toLowerCase().includes("failed") || log.includes("✗")) colorClass = "text-red-400";
    else if (log.toLowerCase().includes("success") || log.includes("✓") || log.toLowerCase().includes("completed")) colorClass = "text-green-400";
    else if (log.toLowerCase().includes("starting") || log.includes("🚀")) colorClass = "text-cyan-400";
    else if (log.toLowerCase().includes("warning") || log.includes("⚠")) colorClass = "text-yellow-400";
    
    return (
        <div key={i} className={`${colorClass} border-l-2 border-zinc-800 pl-2 py-0.5 break-all whitespace-pre-wrap`}>
          <span className="text-zinc-600 mr-2 text-[10px]">[{i}]</span>
          {log}
        </div>
    );
  };

  useEffect(() => {
    if (terminalEndRef.current) {
      terminalEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs]);

  return (
    <main className="min-h-screen p-8 max-w-7xl mx-auto">
      <header className="mb-12 flex justify-between items-center">
        <div>
          <h1 className="text-4xl font-bold mb-2">AI Clipper Dashboard</h1>
          <p className="text-gray-400">Automate your CoD clips detection, editing and uploading.</p>
        </div>
        <div className="flex gap-4">
          {status && (
            <Button variant="destructive" onClick={handleStop} className="gap-2 bg-red-900/50 hover:bg-red-900 text-red-200 border border-red-800">
               <XCircle className="w-4 h-4" /> Stop Process
            </Button>
          )}
          <Link href="/config">
            <Button variant="outline" className="gap-2">
              <Settings className="w-4 h-4" /> Pipeline Settings
            </Button>
          </Link>
          <div className={`px-4 py-2 rounded-full text-sm font-medium flex items-center gap-2 ${status ? 'bg-blue-900/30 text-blue-400 border border-blue-800' : 'bg-green-900/30 text-green-400 border border-green-800'}`}>
            {status ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
            {status || "System Ready"}
          </div>
        </div>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
        <div className="md:col-span-3 space-y-8">
          <Card className="bg-zinc-900/50 border-zinc-800 shadow-xl">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Play className="w-5 h-5 text-blue-500" /> Start New Job
              </CardTitle>
              <CardDescription>Enter a source and configure your pipeline.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-400 mb-2">Twitch URL or Local Path</label>
                  <Input 
                    type="text" 
                    value={streamInput}
                    onChange={(e) => setStreamInput(e.target.value)}
                    disabled={useObs}
                    placeholder={useObs ? "Using OBS Default Path..." : "https://twitch.tv/videos/..."}
                    className="bg-black border-zinc-800 disabled:opacity-50"
                  />
                </div>
                
                <div className="flex items-center gap-2">
                  <input 
                    type="checkbox" 
                    id="useObs" 
                    checked={useObs} 
                    onChange={(e) => setUseObs(e.target.checked)} 
                    className="w-4 h-4 rounded border-zinc-700 bg-zinc-800 text-blue-500 focus:ring-blue-500"
                  />
                  <label htmlFor="useObs" className="text-sm font-medium text-zinc-300">Use OBS Default Path</label>
                </div>
                {useObs && (
                    <div className="mt-4">
                        <label className="block text-sm font-medium text-gray-400 mb-2">Select OBS Video</label>
                        <select 
                            value={selectedObsVideo}
                            onChange={(e) => setSelectedObsVideo(e.target.value)}
                            className="w-full bg-black border border-zinc-800 rounded-lg p-2 text-sm text-white"
                        >
                            <option value="">Select a video...</option>
                            {obsVideos.map((v, i) => (
                                <option key={i} value={v.path}>{v.name}</option>
                            ))}
                        </select>
                    </div>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                <div className="flex items-center gap-3 p-4 bg-black/50 border border-zinc-800 rounded-lg hover:border-zinc-700 transition-colors">
                  <input type="checkbox" checked={vertical} onChange={(e) => setVertical(e.target.checked)} className="w-5 h-5 rounded border-zinc-700 bg-zinc-800 text-blue-500 focus:ring-blue-500" />
                  <div>
                    <div className="text-sm font-medium">Vertical</div>
                    <div className="text-xs text-gray-500">9:16 Shorts</div>
                  </div>
                </div>
                
                <div className="flex items-center gap-3 p-4 bg-black/50 border border-zinc-800 rounded-lg hover:border-zinc-700 transition-colors">
                  <input type="checkbox" checked={upload} onChange={(e) => setUpload(e.target.checked)} className="w-5 h-5 rounded border-zinc-700 bg-zinc-800 text-blue-500 focus:ring-blue-500" />
                  <div>
                    <div className="text-sm font-medium">Auto Upload</div>
                    <div className="text-xs text-gray-500">Drive/Buffer</div>
                  </div>
                </div>

                <div className="flex items-center gap-3 p-4 bg-black/50 border border-zinc-800 rounded-lg hover:border-zinc-700 transition-colors">
                  <input type="checkbox" checked={longVideo} onChange={(e) => setLongVideo(e.target.checked)} className="w-5 h-5 rounded border-zinc-700 bg-zinc-800 text-blue-500 focus:ring-blue-500" />
                  <div>
                    <div className="text-sm font-medium">Long Video</div>
                    <div className="text-xs text-gray-500">Adv detection</div>
                  </div>
                </div>
              </div>

              <Button 
                onClick={handleProcess}
                disabled={loading || (!streamInput && !useObs)}
                className="w-full py-6 text-lg font-bold"
              >
                {loading ? <Loader2 className="w-5 h-5 mr-2 animate-spin" /> : <Play className="w-5 h-5 mr-2 fill-current" />}
                Start Processing
              </Button>
            </CardContent>
          </Card>

          {showTerminal && (
            <Card className="bg-black border-zinc-800 shadow-2xl overflow-hidden ring-1 ring-zinc-700">
              <CardHeader className="bg-zinc-900/50 py-3 flex flex-row items-center justify-between">
                <CardTitle className="text-sm font-mono flex items-center gap-2">
                  <TerminalIcon className="w-4 h-4 text-green-500" /> Live Process Output
                </CardTitle>
                <div className="flex items-center gap-2">
                    <Button variant="ghost" size="sm" className="h-7 text-[10px] text-zinc-400" onClick={() => setLogs([])}>Clear</Button>
                    <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => setShowTerminal(false)}>
                    <XCircle className="w-4 h-4 text-zinc-500" />
                    </Button>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <div className="bg-black p-4 font-mono text-[11px] h-96 overflow-y-auto space-y-0.5 scrollbar-thin scrollbar-thumb-zinc-800">
                  {logs.length === 0 ? (
                    <div className="text-zinc-700 animate-pulse">Waiting for process output...</div>
                  ) : (
                    logs.map((log, i) => renderLogLine(log, i))
                  )}
                  {isWaitingForInput && (
                    <div className="flex gap-2 p-2 border-t border-zinc-800 mt-2 bg-zinc-900/50 rounded">
                        <Input 
                            value={inputBuffer} 
                            onChange={(e) => setInputBuffer(e.target.value)}
                            placeholder="Enter selection (e.g. 1)..."
                            className="bg-black border-zinc-700 text-xs h-8"
                            onKeyDown={(e) => e.key === 'Enter' && handleSendInput()}
                        />
                        <Button onClick={handleSendInput} size="sm" className="h-8">Send</Button>
                    </div>
                  )}
                  <div ref={terminalEndRef} />
                </div>
              </CardContent>
            </Card>
          )}

          <section className="space-y-4">
            <h2 className="text-xl font-semibold flex items-center gap-2 px-2">
              <Film className="w-5 h-5 text-purple-500" /> Recent Clips
            </h2>
            
            {clips.length === 0 ? (
              <div className="text-center py-12 text-zinc-500 border-2 border-dashed border-zinc-800 rounded-lg">
                No clips generated yet. Start a job to see them here.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {clips.map((clip, i) => (
                  <Card key={i} className="bg-black border-zinc-800 overflow-hidden group hover:border-blue-500/50 transition-all">
                    <div className="aspect-video bg-zinc-800 flex items-center justify-center relative">
                      <Film className="w-12 h-12 text-zinc-700 group-hover:text-blue-500/30 transition-colors" />
                      <div className="absolute bottom-2 right-2 bg-black/80 px-2 py-1 rounded text-[10px] font-mono">
                        {(clip.size / 1024 / 1024).toFixed(1)} MB
                      </div>
                    </div>
                    <div className="p-3 flex justify-between items-start">
                      <div className="min-w-0">
                        <div className="text-sm font-medium truncate mb-1" title={clip.name}>{clip.name}</div>
                        <div className="text-[10px] text-zinc-500">{new Date(clip.modified * 1000).toLocaleString()}</div>
                      </div>
                      <Button size="icon" variant="ghost" className="h-8 w-8 shrink-0">
                        <ExternalLink className="w-4 h-4 text-zinc-500" />
                      </Button>
                    </div>
                  </Card>
                ))}
              </div>
            )}
          </section>
        </div>

        <div className="space-y-8">
          <Card className="bg-zinc-900/50 border-zinc-800 shadow-xl">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <Settings className="w-5 h-5 text-gray-400" /> Quick Setup
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <div>
                <label className="block text-sm font-medium text-gray-400 mb-2">Color Grading (LUT)</label>
                <select 
                  value={lut}
                  onChange={(e) => setLut(e.target.value)}
                  className="w-full bg-black border border-zinc-800 rounded-lg p-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-blue-500"
                >
                  {luts.length === 0 ? (
                    <option value="">{lutsError ? "Error loading LUTs" : "No LUTs found"}</option>
                  ) : (
                    luts.map((l) => (
                      <option key={l} value={l}>
                        {formatLutName(l)}
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div className="space-y-3">
                <div className="flex justify-between items-center text-sm">
                  <span className="text-gray-400">Skip Detection</span>
                  <input type="checkbox" checked={skipDetection} onChange={(e) => setSkipDetection(e.target.checked)} />
                </div>
                <div className="flex justify-between items-center text-sm">
                  <span className="text-gray-400">Skip Extraction</span>
                  <input type="checkbox" checked={skipExtraction} onChange={(e) => setSkipExtraction(e.target.checked)} />
                </div>
              </div>

              <div className="pt-4 border-t border-zinc-800">
                <div className="flex items-center gap-2 text-xs text-yellow-500 mb-4 bg-yellow-500/10 p-2 rounded">
                  <AlertCircle className="w-3 h-3" />
                  GPU acceleration is active (NVIDIA)
                </div>
                <div className="text-[10px] text-zinc-600 space-y-1">
                  <p>• Backend: EasyOCR (Batch)</p>
                  <p>• Buffer Hooked: Enabled</p>
                  <p>• Daily Limit: 10 clips</p>
                </div>
                <Link href="/config">
                  <Button variant="link" className="text-[10px] p-0 h-auto mt-4 text-blue-500">Advanced settings →</Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </main>
  );
}

"use client";

import { useState, useEffect } from "react";
import { Save, ChevronLeft, Settings2, Eye, Layout } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from "@/components/ui/card";
import axios from "axios";
import Link from "next/link";

const API_BASE = "/api";

export default function ConfigPage() {
  const [config, setConfig] = useState<any>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const fetchConfig = async () => {
      try {
        const res = await axios.get(`${API_BASE}/config`);
        setConfig(res.data);
      } catch (err) {
        console.error("Failed to fetch config", err);
      }
    };
    fetchConfig();
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      await axios.post(`${API_BASE}/config`, config);
      alert("Configuration saved successfully!");
    } catch (err) {
      console.error("Failed to save config", err);
    }
    setSaving(false);
  };

  if (!config) return <div className="p-8 text-center">Loading configuration...</div>;

  return (
    <main className="min-h-screen p-8 max-w-4xl mx-auto">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <Link href="/" className="text-sm text-zinc-500 hover:text-white flex items-center gap-1 mb-2 transition-colors">
            <ChevronLeft className="w-4 h-4" /> Back to Dashboard
          </Link>
          <h1 className="text-3xl font-bold flex items-center gap-3">
            <Settings2 className="w-8 h-8 text-blue-500" /> Pipeline Configuration
          </h1>
        </div>
        <Button onClick={handleSave} disabled={saving} className="gap-2">
          {saving ? "Saving..." : <><Save className="w-4 h-4" /> Save Changes</>}
        </Button>
      </div>

      <div className="space-y-6">
        <Card className="bg-zinc-900/50 border-zinc-800">
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Eye className="w-5 h-5 text-purple-400" /> OCR Engine
            </CardTitle>
            <CardDescription>Configure how kills are detected from video frames.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-400">Backend</label>
                <select 
                  value={config.ocr.backend}
                  onChange={(e) => setConfig({...config, ocr: {...config.ocr, backend: e.target.value}})}
                  className="w-full bg-black border border-zinc-800 rounded-md p-2 text-sm"
                >
                  <option value="easyocr">EasyOCR (Recommended)</option>
                  <option value="tesseract">Tesseract</option>
                  <option value="paddleocr">PaddleOCR</option>
                </select>
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-400">GPU Device Index</label>
                <Input 
                  type="number" 
                  value={config.ocr.gpuDevice}
                  onChange={(e) => setConfig({...config, ocr: {...config.ocr, gpuDevice: parseInt(e.target.value)}})}
                  className="bg-black border-zinc-800"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-400">Confidence Threshold</label>
                <Input 
                  type="number" 
                  step="0.1"
                  value={config.ocr.confidenceThreshold}
                  onChange={(e) => setConfig({...config, ocr: {...config.ocr, confidenceThreshold: parseFloat(e.target.value)}})}
                  className="bg-black border-zinc-800"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium text-zinc-400">Min Kill Score</label>
                <Input 
                  type="number" 
                  step="0.1"
                  value={config.ocr.minKillScore}
                  onChange={(e) => setConfig({...config, ocr: {...config.ocr, minKillScore: parseFloat(e.target.value)}})}
                  className="bg-black border-zinc-800"
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-zinc-900/50 border-zinc-800">
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Layout className="w-5 h-5 text-green-400" /> Detection Zones
            </CardTitle>
            <CardDescription>Define screen areas to scan for kill information.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {Object.keys(config.detectionZones).map((zoneKey) => (
              <div key={zoneKey} className="p-4 bg-black/50 border border-zinc-800 rounded-lg space-y-4">
                <div className="flex justify-between items-center">
                  <h4 className="font-semibold text-zinc-200 capitalize">{zoneKey.replace('_', ' ')}</h4>
                  <span className="text-[10px] text-zinc-500 uppercase tracking-widest font-mono">ID: {zoneKey}</span>
                </div>
                <div className="grid grid-cols-4 gap-4">
                  <div className="space-y-1">
                    <label className="text-[10px] text-zinc-500 uppercase">Left (%)</label>
                    <Input 
                      type="number" step="0.01"
                      value={config.detectionZones[zoneKey].left}
                      onChange={(e) => {
                        const newZones = {...config.detectionZones};
                        newZones[zoneKey].left = parseFloat(e.target.value);
                        setConfig({...config, detectionZones: newZones});
                      }}
                      className="h-8 text-xs bg-zinc-900 border-zinc-800"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] text-zinc-500 uppercase">Top (%)</label>
                    <Input 
                      type="number" step="0.01"
                      value={config.detectionZones[zoneKey].top}
                      onChange={(e) => {
                        const newZones = {...config.detectionZones};
                        newZones[zoneKey].top = parseFloat(e.target.value);
                        setConfig({...config, detectionZones: newZones});
                      }}
                      className="h-8 text-xs bg-zinc-900 border-zinc-800"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] text-zinc-500 uppercase">Width (%)</label>
                    <Input 
                      type="number" step="0.01"
                      value={config.detectionZones[zoneKey].width}
                      onChange={(e) => {
                        const newZones = {...config.detectionZones};
                        newZones[zoneKey].width = parseFloat(e.target.value);
                        setConfig({...config, detectionZones: newZones});
                      }}
                      className="h-8 text-xs bg-zinc-900 border-zinc-800"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[10px] text-zinc-500 uppercase">Height (%)</label>
                    <Input 
                      type="number" step="0.01"
                      value={config.detectionZones[zoneKey].height}
                      onChange={(e) => {
                        const newZones = {...config.detectionZones};
                        newZones[zoneKey].height = parseFloat(e.target.value);
                        setConfig({...config, detectionZones: newZones});
                      }}
                      className="h-8 text-xs bg-zinc-900 border-zinc-800"
                    />
                  </div>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

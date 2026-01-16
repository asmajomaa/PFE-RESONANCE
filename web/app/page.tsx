
"use client";

import { useEffect, useState } from "react";
import Layout from "./components/Layout";
import ResonanceField from "./components/ResonanceField";

export default function Home() {
  const [graphData, setGraphData] = useState<{ nodes: any[], links: any[] }>({ nodes: [], links: [] });
  const [selectedNode, setSelectedNode] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(false);

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  // 1. Fetch Graph
  const fetchGraph = async () => {
    try {
      const res = await fetch(`${API_URL}/graph`);
      const data = await res.json();
      setGraphData(data);
    } catch (err) {
      console.error("Failed to fetch graph:", err);
      // Fallback dummy for visual preview
      setGraphData({
        nodes: [
          { id: 0, label: "Quantum Resonance Theory", group: 1, val: 20 },
          { id: 1, label: "Harmonic Oscillator Ex", group: 2, val: 10 }
        ],
        links: [{ source: 0, target: 1 }]
      });
    }
  };

  useEffect(() => {
    fetchGraph();
  }, []);

  // 2. Handle Selection
  const handleNodeSelect = async (id: number) => {
    setIsLoading(true);
    try {
      const [insightsRes, quizRes, qcmRes, exercisesRes] = await Promise.all([
        fetch(`${API_URL}/insights/${id}`),
        fetch(`${API_URL}/quiz/${id}`),
        fetch(`${API_URL}/qcm/${id}`),
        fetch(`${API_URL}/exercises/${id}`)
      ]);

      const insights = await insightsRes.json();
      const quiz = await quizRes.json();
      const qcm = await qcmRes.json();
      const exercises = await exercisesRes.json();

      setSelectedNode({
        ...insights,
        quiz: quiz.quiz || [],
        qcm: qcm.qcm || [],
        exercises: exercises.exercises || []
      });
    } catch (err) {
      console.error("Failed to fetch node data:", err);
      const basicNode = graphData.nodes.find(n => n.id === id);
      setSelectedNode({
        id,
        label: basicNode?.label || "Unknown Node",
        summary: "Failed to load detailed insights.",
        quiz: [],
        qcm: [],
        exercises: []
      });
    } finally {
      setIsLoading(false);
    }
  };

  // 3. Handle Upload
  const handleUpload = async () => {
    // Simple prompt for the demo
    const text = prompt("Enter text to process into the resonance field:");
    if (!text) return;

    const fileName = prompt("Enter a name for this source:", "Untitled Source");

    try {
      const formData = new FormData();
      const blob = new Blob([text], { type: 'text/plain' });
      formData.append('file', blob, fileName || 'upload.txt');

      const res = await fetch(`${API_URL}/upload`, {
        method: 'POST',
        body: formData
      });

      if (res.ok) {
        alert("Content processed! Refreshing field...");
        fetchGraph();
      }
    } catch (err) {
      alert("Upload failed. Is the server running?");
    }
  };

  return (
    <Layout
      sources={graphData.nodes}
      selectedNode={selectedNode}
      onNodeSelect={handleNodeSelect}
      onUpload={handleUpload}
    >
      <div className="w-full h-full relative">
        <ResonanceField data={graphData} onNodeSelect={handleNodeSelect} />
        {isLoading && (
          <div className="absolute inset-0 bg-white/20 backdrop-blur-sm flex items-center justify-center pointer-events-none">
            <div className="px-4 py-2 bg-white rounded-full shadow-lg border border-indigo-100 flex items-center gap-2">
              <div className="w-2 h-2 bg-indigo-500 rounded-full animate-pulse" />
              <span className="text-xs font-semibold text-indigo-700 uppercase tracking-widest">Resonating...</span>
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
}

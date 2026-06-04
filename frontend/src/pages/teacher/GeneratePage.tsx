import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import UserDropdown from "@/components/UserDropdown";
import ChatOverlay from "@/components/ChatOverlay";
import TeacherSidebar from "@/components/TeacherSidebar";

interface GraphNode {
  id: number;
  label: string;
  type: string;
}

export default function GeneratePage() {
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [mode, setMode] = useState<"quiz" | "exercises">("quiz");
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedContent, setGeneratedContent] = useState<any>(null);
  const [feedback, setFeedback] = useState<Record<number, number>>({});
  
  const [showChat, setShowChat] = useState(false);
  const [chatMessages, setChatMessages] = useState<{role: string, content: string}[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [isRefining, setIsRefining] = useState(false);
  const [isValidated, setIsValidated] = useState(false);

  const navigate = useNavigate();
  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

  useEffect(() => {
    fetch(`${API_URL}/graph`)
      .then((res) => res.json())
      .then((data) => setNodes(data.nodes || []))
      .catch((err) => console.error("Failed to fetch nodes:", err));
  }, [API_URL]);

  const handleGenerate = async () => {
    if (!selectedNode) return;
    setIsGenerating(true);
    setGeneratedContent(null);
    try {
      const endpoint = mode === "quiz" 
        ? `${API_URL}/quiz/${selectedNode.id}`
        : `${API_URL}/exercises/${selectedNode.id}`;
      
      const res = await fetch(endpoint);
      const data = await res.json();
      setGeneratedContent(data);
      setIsValidated(false);
      setShowChat(false);
      setChatMessages([]);
    } catch (err) {
      console.error("Generation failed:", err);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleChatSubmit = async () => {
    if (!chatInput.trim()) return;
    const userMsg = { role: 'user', content: chatInput };
    setChatMessages(prev => [...prev, userMsg]);
    setChatInput('');
    setIsRefining(true);
    setIsValidated(false);

    try {
      const nodeIds = selectedNode ? [selectedNode.id] : [];
      const res = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: chatInput,
          node_ids: nodeIds,
          context: generatedContent ? JSON.stringify(generatedContent).slice(0, 800) : undefined,
        }),
      });
      const data = await res.json();
      const reply = data.response || data.content || data.message || 'Content updated based on your feedback.';
      setChatMessages(prev => [...prev, { role: 'system', content: reply }]);

      // Re-generate content after refinement feedback
      if (selectedNode) {
        const endpoint = mode === 'quiz'
          ? `${API_URL}/quiz/${selectedNode.id}`
          : `${API_URL}/exercises/${selectedNode.id}`;
        const refreshRes = await fetch(endpoint);
        if (refreshRes.ok) {
          const refreshed = await refreshRes.json();
          setGeneratedContent(refreshed);
        }
      }
    } catch (err) {
      setChatMessages(prev => [...prev, { role: 'system', content: 'Refinement failed. Please try again.' }]);
    } finally {
      setIsRefining(false);
    }
  };

  const handleFeedback = async (id: number, rating: number) => {
    setFeedback(prev => ({ ...prev, [id]: rating }));
    try {
      await fetch(`${API_URL}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          content_type: mode,
          node_id: selectedNode?.id,
          rating,
          comment: "Teacher manual generation"
        })
      });
    } catch (err) {
      console.error("Feedback failed:", err);
    }
  };

  const handlePublish = async () => {
    if (!selectedNode || !generatedContent) return;
    try {
      const response = await fetch(`${API_URL}/publish_content/${selectedNode.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode,
          content: generatedContent
        })
      });
      if (response.ok) {
        setIsValidated(true);
        setShowChat(false);
      }
    } catch (err) {
      console.error("Publish failed:", err);
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-black/60 -z-10"></div>

      <div className="flex min-h-screen">
        <TeacherSidebar />

        <main className="flex-1 min-h-screen pb-32">
          <header className="px-12 py-6 flex justify-end">
            <UserDropdown />
          </header>

          <div className="max-w-5xl mx-auto px-12 pt-12">
            <div className="mb-12">
              <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-2">
                Resonance <span className="text-primary font-bold">Synthesis</span>
              </h1>
              <p className="text-white/40 text-lg font-light tracking-wide">Orchestrate the creation of pedagogical content clusters.</p>
            </div>

            <div className="glass-panel rounded-3xl border-white/10 p-8 mb-12 flex flex-col md:flex-row gap-6 items-end">
              <div className="flex-1 space-y-3">
                <label className="text-[10px] font-black text-white/30 uppercase tracking-[0.3em] ml-2">Target Concept Node</label>
                <select 
                  className="w-full bg-white/5 border border-white/10 rounded-2xl px-6 py-4 text-white outline-none focus:border-primary/40 transition-all"
                  onChange={(e) => {
                    const node = nodes.find(n => n.id === parseInt(e.target.value));
                    setSelectedNode(node || null);
                  }}
                >
                  <option value="">Select a Knowledge Node...</option>
                  {nodes.map(node => (
                    <option key={node.id} value={node.id} className="bg-slate-900 text-white">
                      {node.label} [{node.type.toUpperCase()}]
                    </option>
                  ))}
                </select>
              </div>

              <div className="w-full md:w-64 space-y-3">
                <label className="text-[10px] font-black text-white/30 uppercase tracking-[0.3em] ml-2">Synthesis Mode</label>
                <div className="flex bg-white/5 p-1 rounded-2xl border border-white/10">
                  <button 
                    onClick={() => setMode("quiz")}
                    className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase tracking-widest transition-all ${mode === "quiz" ? "bg-primary text-on-primary shadow-lg" : "text-white/40 hover:text-white"}`}
                  >
                    Quiz
                  </button>
                  <button 
                    onClick={() => setMode("exercises")}
                    className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase tracking-widest transition-all ${mode === "exercises" ? "bg-primary text-on-primary shadow-lg" : "text-white/40 hover:text-white"}`}
                  >
                    Exercise
                  </button>
                </div>
              </div>

              <button 
                onClick={handleGenerate}
                disabled={!selectedNode || isGenerating}
                className="bg-primary hover:bg-primary-dim text-on-primary px-10 py-4 rounded-2xl font-black uppercase tracking-[0.2em] text-[10px] transition-all hover:shadow-[0_0_40px_rgba(76,174,84,0.3)] flex items-center gap-2 disabled:opacity-30"
              >
                <span className="material-symbols-outlined text-lg">{isGenerating ? 'sync' : 'bolt'}</span>
                {isGenerating ? 'Synthesizing...' : 'Run Synthesis'}
              </button>
            </div>

            {isGenerating && (
              <div className="text-center py-20 animate-pulse">
                <div className="w-20 h-20 rounded-3xl bg-primary/10 border border-primary/20 flex items-center justify-center mx-auto mb-6">
                  <span className="material-symbols-outlined text-4xl text-primary animate-spin">sync</span>
                </div>
                <p className="text-primary text-sm font-bold uppercase tracking-[0.3em]">Processing Neural Weights...</p>
              </div>
            )}

            {generatedContent && (
              <div className="space-y-6">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-xl font-bold text-white uppercase tracking-tighter">Generated Output</h2>
                  <span className="px-4 py-1.5 rounded-full bg-primary/10 border border-primary/20 text-primary text-[10px] font-black uppercase tracking-widest">
                    Source: {selectedNode?.label}
                  </span>
                </div>

                {mode === "quiz" && generatedContent.questions?.map((q: any, idx: number) => (
                  <div key={idx} className="glass-panel rounded-3xl border-white/10 p-8 space-y-6">
                    <div className="flex justify-between items-start">
                      <p className="text-xl text-white font-light leading-relaxed max-w-3xl">
                        <span className="text-primary font-bold mr-4 text-sm tracking-widest opacity-50">Q{idx + 1}</span>
                        {q.question}
                      </p>
                      <div className="flex gap-2">
                        <button onClick={() => handleFeedback(idx, 1)} className={`w-10 h-10 rounded-xl flex items-center justify-center transition-all ${feedback[idx] === 1 ? 'bg-primary text-on-primary' : 'bg-white/5 text-white/30 hover:text-white hover:bg-white/10'}`}>
                          <span className="material-symbols-outlined text-xl">thumb_up</span>
                        </button>
                        <button onClick={() => handleFeedback(idx, -1)} className={`w-10 h-10 rounded-xl flex items-center justify-center transition-all ${feedback[idx] === -1 ? 'bg-red-500 text-white' : 'bg-white/5 text-white/30 hover:text-red-400 hover:bg-white/10'}`}>
                          <span className="material-symbols-outlined text-xl">thumb_down</span>
                        </button>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {q.options?.map((opt: string, oIdx: number) => (
                        <div key={oIdx} className={`px-6 py-4 rounded-2xl border transition-all text-sm ${opt === q.correct_answer ? 'border-primary/40 bg-primary/10 text-primary font-bold' : 'border-white/5 bg-white/[0.02] text-white/60'}`}>
                          {opt}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}

                {mode === "exercises" && (
                   <div className="glass-panel rounded-3xl border-white/10 p-8">
                     <pre className="text-white/80 font-mono text-sm whitespace-pre-wrap">
                       {JSON.stringify(generatedContent, null, 2)}
                     </pre>
                   </div>
                )}

                <div className="flex flex-col md:flex-row items-center gap-4 mt-12 pt-8 border-t border-white/10">
                  <button 
                    onClick={handlePublish}
                    className={`flex-1 w-full py-4 rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${isValidated ? 'bg-white text-black shadow-[0_0_30px_rgba(255,255,255,0.3)]' : 'bg-primary text-on-primary hover:scale-[1.02] shadow-[0_0_20px_rgba(76,174,84,0.3)]'}`}
                  >
                    <span className="material-symbols-outlined">{isValidated ? 'verified' : 'publish'}</span>
                    {isValidated ? 'Published successfully' : 'Validate & Publish'}
                  </button>
                  <div className="flex w-full md:w-auto gap-4">
                    <button 
                      onClick={handleGenerate}
                      className="flex-1 md:flex-none px-8 py-4 bg-white/5 border border-white/10 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-white/10 transition-all flex items-center justify-center gap-2"
                    >
                      <span className="material-symbols-outlined">refresh</span>
                      Regenerate
                    </button>
                    <button 
                      onClick={() => setShowChat(!showChat)}
                      className={`flex-1 md:flex-none px-8 py-4 border rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${showChat ? 'bg-blue-500/20 border-blue-500/50 text-blue-400' : 'bg-white/5 border-white/10 text-white hover:bg-white/10'}`}
                    >
                      <span className="material-symbols-outlined">chat</span>
                      Refine via Chat
                    </button>
                  </div>
                </div>

                <ChatOverlay 
                  isOpen={showChat}
                  onClose={() => setShowChat(false)}
                  messages={chatMessages}
                  onSendMessage={handleChatSubmit}
                  isRefining={isRefining}
                  input={chatInput}
                  onInputChange={(val) => setChatInput(val)}
                />

              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

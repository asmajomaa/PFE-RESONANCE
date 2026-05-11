"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";

interface GraphNode {
  id: number;
  label: string;
  type: string;
}

interface QuizQuestion {
  question: string;
  options: string[];
  correct_answer: string;
}

export default function GeneratePage() {
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [mode, setMode] = useState<"quiz" | "exercises">("quiz");
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedContent, setGeneratedContent] = useState<any>(null);
  const [feedback, setFeedback] = useState<Record<number, number>>({});
  
  // New States for Chat Refinement
  const [showChat, setShowChat] = useState(false);
  const [chatMessages, setChatMessages] = useState<{role: string, content: string}[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [isRefining, setIsRefining] = useState(false);
  const [isValidated, setIsValidated] = useState(false);

  const router = useRouter();

  // Fetch nodes for selection
  useEffect(() => {
    fetch("http://localhost:5000/graph")
      .then((res) => res.json())
      .then((data) => setNodes(data.nodes || []))
      .catch((err) => console.error("Failed to fetch nodes:", err));
  }, []);

  const handleGenerate = async () => {
    if (!selectedNode) return;
    setIsGenerating(true);
    setGeneratedContent(null);
    try {
      const endpoint = mode === "quiz" 
        ? `http://localhost:5000/quiz/${selectedNode.id}`
        : `http://localhost:5000/exercises/${selectedNode.id}`;
      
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

  const handleChatSubmit = () => {
    if (!chatInput.trim()) return;
    const newMsg = { role: 'user', content: chatInput };
    setChatMessages(prev => [...prev, newMsg]);
    setChatInput('');
    setIsRefining(true);
    setIsValidated(false);

    // Simulate AI refinement process
    setTimeout(() => {
      setChatMessages(prev => [...prev, { role: 'system', content: 'I have regenerated the content based on your feedback. Please review the updated version above.' }]);
      setIsRefining(false);
      
      // Simulate a change in the generated content (e.g. reverse options to show it updated)
      setGeneratedContent((prev: any) => {
         if (!prev || !prev.questions) return prev;
         return {
           ...prev,
           questions: prev.questions.map((q: any) => ({
             ...q,
             options: [...q.options].reverse()
           }))
         };
      });
    }, 2000);
  };

  const handleFeedback = async (id: number, rating: number) => {
    setFeedback(prev => ({ ...prev, [id]: rating }));
    try {
      await fetch("http://localhost:5000/feedback", {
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

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-black/60 -z-10"></div>

      <div className="flex min-h-screen">
        {/* Sidebar Nav */}
        <aside className="hidden md:flex flex-col w-72 bg-black/40 border-r border-white/5 backdrop-blur-2xl sticky top-0 h-screen">
          <div className="p-8">
            <Link href="/teacher" className="flex items-center gap-3 group">
              <div className="w-8 h-8 rounded-lg bg-primary/20 flex items-center justify-center border border-primary/30 group-hover:border-primary/60 transition-all">
                <span className="material-symbols-outlined text-primary text-xl">blur_on</span>
              </div>
              <span className="text-[10px] font-black tracking-[0.3em] text-white uppercase">Resonance</span>
            </Link>
          </div>
          
          <nav className="flex-1 px-6 space-y-1">
            <Link href="/teacher" className="flex items-center gap-3 px-4 py-3 text-white/50 hover:text-white hover:bg-white/5 rounded-xl transition-all">
              <span className="material-symbols-outlined text-[20px]">dashboard</span>
              <span className="text-[10px] font-bold uppercase tracking-widest">Dashboard</span>
            </Link>
            <Link href="/teacher/generate" className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 border border-primary/20 rounded-xl transition-all">
              <span className="material-symbols-outlined text-[20px]">auto_awesome</span>
              <span className="text-[10px] font-bold uppercase tracking-widest">AI Generator</span>
            </Link>
            <Link href="/teacher/neural-map" className="flex items-center gap-3 px-4 py-3 text-white/50 hover:text-white hover:bg-white/5 rounded-xl transition-all">
              <span className="material-symbols-outlined text-[20px]">hub</span>
              <span className="text-[10px] font-bold uppercase tracking-widest">Neural Map</span>
            </Link>
          </nav>
        </aside>

        <main className="flex-1 min-h-screen pb-32">
          <header className="px-12 py-6 flex justify-end">
            <UserDropdown />
          </header>

          <div className="max-w-5xl mx-auto px-12 pt-12">
            <div className="mb-12">
              <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-2">
                Neural <span className="text-primary font-bold">Synthesis</span>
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

            {/* Results */}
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

                {/* Action Toolbar */}
                <div className="flex flex-col md:flex-row items-center gap-4 mt-12 pt-8 border-t border-white/10">
                  <button 
                    onClick={() => { setIsValidated(true); setShowChat(false); }}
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

                {/* Refinement Chat Interface */}
                {showChat && (
                  <div className="mt-8 glass-panel rounded-3xl border-blue-500/30 bg-blue-900/10 p-6 md:p-8 animate-in slide-in-from-top-4 duration-300 flex flex-col h-[500px]">
                    <div className="flex items-center gap-3 mb-6 border-b border-white/10 pb-6">
                      <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center border border-blue-500/40 shadow-[0_0_15px_rgba(59,130,246,0.3)]">
                        <span className="material-symbols-outlined text-blue-400 text-lg">smart_toy</span>
                      </div>
                      <div>
                        <h3 className="text-blue-400 font-bold uppercase tracking-widest text-xs">AI Synthesis Assistant</h3>
                        <p className="text-[10px] text-white/40 uppercase tracking-widest">Iterative Refinement Protocol</p>
                      </div>
                    </div>
                    
                    <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-6 pr-4 mb-6">
                      <div className="flex justify-start">
                        <div className="max-w-[85%] bg-blue-500/10 border border-blue-500/20 text-white/80 p-5 rounded-2xl rounded-tl-none text-sm leading-relaxed">
                          How would you like to refine this generation? You can ask me to make it harder, focus on specific concepts, or change the overall structure.
                        </div>
                      </div>
                      {chatMessages.map((msg, idx) => (
                        <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                          <div className={`max-w-[85%] p-5 rounded-2xl text-sm leading-relaxed ${msg.role === 'user' ? 'bg-primary/20 border border-primary/30 text-white rounded-tr-none' : 'bg-blue-500/10 border border-blue-500/20 text-white/80 rounded-tl-none'}`}>
                            {msg.content}
                          </div>
                        </div>
                      ))}
                      {isRefining && (
                         <div className="flex justify-start">
                           <div className="bg-blue-500/5 border border-blue-500/10 text-blue-400 p-5 rounded-2xl rounded-tl-none text-sm flex items-center gap-4 shadow-[0_0_15px_rgba(59,130,246,0.1)]">
                              <span className="material-symbols-outlined animate-spin text-xl">sync</span>
                              <span className="font-bold tracking-wider">Synthesizing refinements...</span>
                           </div>
                         </div>
                      )}
                    </div>

                    <div className="flex gap-4">
                      <input 
                        type="text" 
                        value={chatInput}
                        onChange={(e) => setChatInput(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleChatSubmit()}
                        placeholder="e.g. Make the second question more difficult..."
                        className="flex-1 bg-white/5 border border-white/10 rounded-2xl px-6 py-5 text-white text-sm outline-none focus:border-blue-500/50 transition-all placeholder:text-white/20"
                      />
                      <button 
                        onClick={handleChatSubmit}
                        disabled={!chatInput.trim() || isRefining}
                        className="w-16 h-16 bg-blue-500 text-white rounded-2xl flex items-center justify-center hover:bg-blue-400 transition-colors disabled:opacity-50 shadow-[0_0_20px_rgba(59,130,246,0.4)]"
                      >
                        <span className="material-symbols-outlined text-2xl">send</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

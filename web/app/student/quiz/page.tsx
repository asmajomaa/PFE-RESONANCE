'use client';

import React, { useState, useEffect } from 'react';
import ProtectedRoute from '../../components/Auth/ProtectedRoute';
import { useAuth } from '../../context/AuthContext';
import Link from 'next/link';

import { useSearchParams } from 'next/navigation';

export default function StudentQuiz() {
  const { token } = useAuth();
  const searchParams = useSearchParams();
  const nodeId = searchParams.get('nodeId');
  
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [selectedOption, setSelectedOption] = useState<number | null>(null);
  const [showResult, setShowResult] = useState(false);
  const [showHint, setShowHint] = useState(false);
  const [timeLeft, setTimeLeft] = useState(45);
  const [quizData, setQuizData] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchQuiz() {
      if (!nodeId) {
        setError("Missing Neural Node ID");
        setLoading(false);
        return;
      }

      try {
        const response = await fetch(`http://localhost:8000/qcm/${nodeId}`, {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        });
        
        if (!response.ok) throw new Error("Failed to synchronize with Neural Engine");
        
        const data = await response.json();
        
        // Transform backend QCM to frontend format
        const transformed = data.qcm.map((q: any, idx: number) => ({
          id: idx,
          question: q.question,
          options: q.options.map((opt: string) => ({
            title: opt,
            description: "" // Backend doesn't provide descriptions yet
          })),
          correctAnswer: q.options.indexOf(q.correct_answer),
          hint: "Frequency patterns suggest this answer is embedded in the source material."
        }));
        
        setQuizData(transformed);
        setLoading(false);
      } catch (err: any) {
        setError(err.message);
        setLoading(false);
      }
    }

    if (token) {
      fetchQuiz();
    }
  }, [nodeId, token]);

  useEffect(() => {
    if (timeLeft > 0 && !showResult && !loading && quizData.length > 0) {
      const timer = setTimeout(() => setTimeLeft(timeLeft - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [timeLeft, showResult, loading, quizData]);

  const handleSubmit = () => {
    if (selectedOption === quizData[currentQuestion].correctAnswer) {
      setShowResult(true);
      setTimeout(() => {
        setShowResult(false);
        if (currentQuestion < quizData.length - 1) {
          setCurrentQuestion(currentQuestion + 1);
          setSelectedOption(null);
          setTimeLeft(45);
        } else {
          alert("Resonance alignment complete!");
          // Maybe redirect back to dashboard
        }
      }, 3000);
    } else {
      alert("Frequency misalignment detected. Try again.");
    }
  };

  const current = quizData[currentQuestion];

  if (loading) {
    return (
      <div className="bg-[#111117] min-h-screen flex items-center justify-center">
        <div className="flex flex-col items-center gap-6">
          <div className="size-20 rounded-full border-4 border-[#0df259]/20 border-t-[#0df259] animate-spin"></div>
          <p className="text-[#0df259] font-black uppercase tracking-[0.4em] animate-pulse">Initializing Neural Sync...</p>
        </div>
      </div>
    );
  }

  if (error || quizData.length === 0) {
    return (
      <div className="bg-[#111117] min-h-screen flex items-center justify-center">
        <div className="glass-panel p-12 rounded-[2rem] border-red-500/30 text-center max-w-md">
          <span className="material-symbols-outlined text-red-500 text-6xl mb-6">error</span>
          <h2 className="text-2xl font-black text-white mb-4 uppercase tracking-tighter">Sync Failed</h2>
          <p className="text-white/60 mb-8">{error || "No quiz data found for this node."}</p>
          <Link href="/student" className="px-8 py-3 bg-white/5 border border-white/10 rounded-xl text-white font-bold uppercase tracking-widest hover:bg-white/10 transition-all">
            Return to Library
          </Link>
        </div>
      </div>
    );
  }

  return (
    <ProtectedRoute allowedRoles={['student']}>
      <div className="font-display bg-[#111117] text-white min-h-screen flex flex-col relative overflow-hidden">
        {/* Background Gradient */}
        <div className="absolute inset-0 z-0 bg-[radial-gradient(circle_at_center,_#183422_0%,_#111117_100%)]"></div>

        {/* Header */}
        <header className="flex items-center justify-between border-b border-white/10 px-10 py-5 bg-[#111117]/80 backdrop-blur-md sticky top-0 z-50">
          <Link href="/student" className="flex items-center gap-4 group cursor-pointer">
            <div className="size-8 text-[#0df259] group-hover:scale-110 transition-transform">
               <span className="material-symbols-outlined text-3xl">waves</span>
            </div>
            <h2 className="text-white text-xl font-black tracking-tight italic">Resonance Engine</h2>
          </Link>
          <div className="flex flex-1 justify-center">
            <nav className="flex items-center gap-10">
              <span className="text-[#0df259] text-sm font-black border-b-2 border-[#0df259] pb-1 uppercase tracking-widest">Active Assessment</span>
              <Link href="/student" className="text-white/60 hover:text-[#0df259] text-sm font-bold transition-colors uppercase tracking-widest">Library</Link>
            </nav>
          </div>
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-3 bg-white/5 pl-2 pr-4 py-1.5 rounded-full border border-white/10 ring-1 ring-white/5">
              <div className="size-8 rounded-full bg-[#0df259]/20 flex items-center justify-center">
                <span className="material-symbols-outlined text-[#0df259] text-sm">person</span>
              </div>
              <span className="text-sm font-black tracking-tight">STUDENT_LINK</span>
            </div>
          </div>
        </header>

        <main className="max-w-[1100px] mx-auto py-12 px-6 w-full relative z-10">
          {/* Dashboard Top Info */}
          <div className="grid grid-cols-12 gap-8 mb-12 items-end">
            <div className="col-span-8">
              <h1 className="text-4xl font-black mb-2 tracking-tighter">Vibrational Mechanics <span className="text-[#0df259] font-light">#04</span></h1>
              <p className="text-white/50 text-lg font-medium tracking-tight">Sound Engineering & Frequency Alignment Module</p>
            </div>
            <div className="col-span-4 flex justify-end">
              <div className="flex gap-4 glass-panel p-5 rounded-2xl border-[#0df259]/30 shadow-[0_0_20px_rgba(13,242,89,0.2)]">
                <div className="flex flex-col items-center">
                  <div className="text-2xl font-black text-[#0df259] tabular-nums">00</div>
                  <div className="text-[10px] uppercase font-black tracking-[0.2em] text-white/40">Min</div>
                </div>
                <div className="text-2xl font-black text-[#0df259] self-center pb-3">:</div>
                <div className="flex flex-col items-center">
                  <div className="text-2xl font-black text-[#0df259] tabular-nums">{timeLeft < 10 ? `0${timeLeft}` : timeLeft}</div>
                  <div className="text-[10px] uppercase font-black tracking-[0.2em] text-white/40">Sec</div>
                </div>
                <div className="ml-2 pl-4 border-l border-white/10 flex items-center">
                  <span className={`material-symbols-outlined text-[#0df259] ${timeLeft < 10 ? 'animate-ping' : 'animate-pulse'}`}>timer</span>
                </div>
              </div>
            </div>
          </div>

          {/* Progress Indicator */}
          <div className="mb-12 px-2">
            <div className="flex justify-between items-center mb-4">
              <span className="text-[11px] font-black tracking-[0.3em] uppercase text-white/40 font-display">Resonance Integrity</span>
              <span className="text-sm font-black text-[#0df259]">40% Synchronized</span>
            </div>
            <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden p-0.5 border border-white/5">
              <div className="h-full bg-gradient-to-r from-[#0df259] to-[#00E5FF] rounded-full shadow-[0_0_15px_#0df259]" style={{ width: '40%' }}></div>
            </div>
          </div>

          {/* Central Quiz Container */}
          <div className="relative group">
            <div className="glass-panel rounded-[2.5rem] p-12 overflow-hidden relative border border-white/10 shadow-2xl">
              {/* Hint Overlay */}
              {showHint && (
                <div className="absolute inset-0 bg-[#102316]/95 z-50 flex flex-col justify-center items-center p-16 backdrop-blur-3xl animate-in fade-in zoom-in duration-500">
                   <div className="max-w-xl text-center">
                    <div className="flex justify-center mb-8">
                       <div className="size-20 rounded-3xl bg-[#0df259]/10 flex items-center justify-center border border-[#0df259]/30">
                          <span className="material-symbols-outlined text-[#0df259] text-5xl">memory_alt</span>
                       </div>
                    </div>
                    <h3 className="text-[#0df259] font-black uppercase tracking-[0.3em] mb-6">Memory Fragment Retrieved</h3>
                    <p className="text-2xl text-white italic leading-relaxed font-light mb-12">
                      {current.hint}
                    </p>
                    <button 
                      onClick={() => setShowHint(false)}
                      className="px-10 py-3.5 border border-[#0df259]/50 bg-[#0df259]/10 text-[#0df259] text-xs font-black uppercase tracking-[0.2em] rounded-xl hover:bg-[#0df259]/20 transition-all active:scale-95"
                    >
                      Return to Sync
                    </button>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-12 gap-12">
                <div className="col-span-4">
                  <div className="aspect-square rounded-[2rem] overflow-hidden border border-white/10 group-hover:border-[#0df259]/30 transition-all duration-700 relative">
                    <div className="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent z-10"></div>
                    <img 
                      src="https://images.unsplash.com/photo-1518770660439-4636190af475?auto=format&fit=crop&q=80&w=1000" 
                      className="w-full h-full object-cover grayscale group-hover:grayscale-0 transition-all duration-1000 scale-110 group-hover:scale-100" 
                      alt="wave pattern"
                    />
                  </div>
                  <div className="mt-8 flex flex-col gap-4">
                    <button 
                      onClick={() => setShowHint(true)}
                      className="w-full py-5 bg-white/5 border border-white/10 rounded-2xl flex items-center justify-center gap-3 hover:border-[#0df259]/50 hover:bg-[#0df259]/5 transition-all group/hint"
                    >
                      <span className="material-symbols-outlined text-lg text-slate-500 group-hover:text-[#0df259] transition-colors">lightbulb</span>
                      <span className="text-xs font-black tracking-widest uppercase text-slate-400 group-hover:text-white transition-colors">Neural Hint</span>
                    </button>
                    <p className="text-[9px] text-center text-white/20 uppercase tracking-[0.4em] font-black">Link Integrity: -5%</p>
                  </div>
                </div>

                <div className="col-span-8 flex flex-col">
                  <div className="mb-10">
                    <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#0df259]/10 border border-[#0df259]/20 text-[#0df259] text-[9px] font-black uppercase tracking-widest mb-6 translate-y-0 group-hover:-translate-y-1 transition-transform">
                      <span className="size-2 rounded-full bg-[#0df259] animate-pulse shadow-[0_0_8px_#0df259]"></span>
                      SYNC_POINT 02 OF 05
                    </div>
                    <h2 className="text-3xl font-black leading-tight tracking-tight text-white mb-2">
                       {current.question}
                    </h2>
                  </div>

                  <div className="flex flex-col gap-4 mb-12">
                    {current.options.map((option, idx) => (
                      <label 
                        key={idx}
                        className={`flex items-center gap-5 rounded-[1.5rem] border p-6 cursor-pointer transition-all duration-300 relative overflow-hidden group/option
                        ${selectedOption === idx ? 'border-[#0df259] bg-[#0df259]/10 ring-1 ring-[#0df259]/30' : 'border-white/10 bg-white/5 hover:border-[#0df259]/40 hover:bg-white/10'}`}
                        onClick={() => setSelectedOption(idx)}
                      >
                        <div className={`size-6 rounded-full border-2 flex items-center justify-center transition-all duration-300
                          ${selectedOption === idx ? 'border-[#0df259] bg-[#0df259]' : 'border-white/20 group-hover/option:border-[#0df259]/50'}`}>
                           {selectedOption === idx && <span className="material-symbols-outlined text-white text-sm font-black">check</span>}
                        </div>
                        <div className="flex grow flex-col relative z-10">
                          <p className={`text-base font-black transition-colors ${selectedOption === idx ? 'text-white' : 'text-slate-200'}`}>{option.title}</p>
                          <p className={`text-xs mt-1 transition-colors ${selectedOption === idx ? 'text-[#0df259]/70' : 'text-slate-500'}`}>{option.description}</p>
                        </div>
                      </label>
                    ))}
                  </div>

                  <div className="flex items-center justify-between mt-auto pt-8 border-t border-white/10">
                    <button className="text-white/30 hover:text-[#0df259] flex items-center gap-2 text-xs font-black uppercase tracking-widest transition-all group">
                      <span className="material-symbols-outlined text-lg group-hover:-translate-x-1 transition-transform">arrow_back</span>
                      Previous Node
                    </button>
                    <button 
                      onClick={handleSubmit}
                      disabled={selectedOption === null}
                      className={`px-12 py-4 rounded-2xl font-black text-sm uppercase tracking-[0.2em] transition-all flex items-center gap-3 shadow-2xl
                        ${selectedOption === null ? 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none' : 'bg-[#0df259] text-[#111117] hover:scale-105 active:scale-95 shadow-[#0df259]/30'}`}
                    >
                      Establish Sync
                      <span className="material-symbols-outlined font-black">bolt</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </main>

        {/* Success Modal */}
        {showResult && (
           <div className="fixed inset-0 bg-[#0a0c10]/95 z-[100] flex items-center justify-center backdrop-blur-xl animate-in fade-in duration-500">
             <div className="text-center animate-in zoom-in slide-in-from-bottom-10 duration-700">
                <div className="text-[#0df259] text-8xl mb-8 flex justify-center">
                   <div className="size-32 rounded-full border-4 border-[#0df259] flex items-center justify-center shadow-[0_0_50px_#0df259]/40">
                      <span className="material-symbols-outlined !text-7xl font-black">verified</span>
                   </div>
                </div>
                <h2 className="text-6xl font-black text-white mb-4 tracking-tighter">Harmonic Alignment!</h2>
                <p className="text-[#0df259] text-2xl font-black tracking-[0.3em] uppercase">SYNC_NODE 02 SUCCESSFUL +150 XP</p>
                <div className="mt-16 flex justify-center gap-6">
                   <div className="h-1.5 w-24 bg-[#0df259] rounded-full shadow-[0_0_15px_#0df259] animate-pulse"></div>
                   <div className="h-1.5 w-24 bg-[#0df259] rounded-full shadow-[0_0_15px_#0df259] animate-pulse" style={{ animationDelay: '0.2s'}}></div>
                   <div className="h-1.5 w-24 bg-[#0df259] rounded-full shadow-[0_0_15px_#0df259] animate-pulse" style={{ animationDelay: '0.4s'}}></div>
                </div>
             </div>
           </div>
        )}

        <footer className="mt-auto py-8 px-10 border-t border-white/5 flex items-center justify-between text-white/20 text-[9px] font-black uppercase tracking-[0.5em]">
          <div className="flex items-center gap-8">
            <div className="flex items-center gap-2">
              <span className="size-1.5 rounded-full bg-[#0df259] shadow-[0_0_8px_#0df259]"></span>
              NEURAL_ENGINE: ACTIVE
            </div>
            <div className="flex items-center gap-2">
              <span className="size-1.5 rounded-full bg-[#0df259] shadow-[0_0_8px_#0df259]"></span>
              SYNC_STATUS: STABLE
            </div>
          </div>
          <div>CORE_V_2.4.0_RESONANCE</div>
        </footer>
      </div>
    </ProtectedRoute>
  );
}

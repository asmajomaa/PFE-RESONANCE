'use client';

import React, { useState, useEffect, Suspense } from 'react';
import { useAuth } from '../../context/AuthContext';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';

interface QuizOption {
  title: string;
  description: string;
}

interface QuizQuestion {
  id: number;
  question: string;
  options: QuizOption[];
  correctAnswer: number;
  hint: string;
}

function QuizContent() {
  const { token, user } = useAuth();
  const searchParams = useSearchParams();
  const nodeId = searchParams.get('node') || '0';

  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [selectedOption, setSelectedOption] = useState<number | null>(null);
  const [showResult, setShowResult] = useState(false);
  const [showHint, setShowHint] = useState(false);
  const [timeLeft, setTimeLeft] = useState(45);
  const [score, setScore] = useState(0);
  const [materialTitle, setMaterialTitle] = useState('Resonance Assessment');

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  // Fallback quiz data when backend has no content
  const fallbackQuiz: QuizQuestion[] = [
    {
      id: 1,
      question: "Which principle of harmonic resonance best explains the frequency alignment found in the source material?",
      options: [
        { title: "Constructive Interference", description: "Alignment of wave peaks resulting in amplified energy" },
        { title: "Destructive Interference", description: "Cancellation of frequencies through phase inversion" },
        { title: "Kinetic Damping", description: "Energy loss in vibration due to resistance" },
        { title: "Acoustic Levitation", description: "Support via standing sound pressure waves" }
      ],
      correctAnswer: 0,
      hint: "...when frequencies achieve a constructive interference pattern, the resulting amplitude is the sum of individual vibrations, creating what we define as the 'Resonance Peak' in acoustic levitation..."
    }
  ];

  useEffect(() => {
    const fetchQuiz = async () => {
      try {
        const response = await fetch(`${API_URL}/quiz/${nodeId}`, {
          headers: token ? { 'Authorization': `Bearer ${token}` } : {},
        });
        if (response.ok) {
          const data = await response.json();
          if (data.questions && data.questions.length > 0) {
            // Map backend response to our format
            const mapped: QuizQuestion[] = data.questions.map((q: any, idx: number) => {
              const options = Array.isArray(q.options) ? q.options : [];
              const correctAnswerStr = q.correct_answer;
              const correctIdx = options.indexOf(correctAnswerStr);
              
              return {
                id: idx + 1,
                question: q.question || '',
                options: options.map((opt: string) => ({ title: opt, description: '' })),
                correctAnswer: correctIdx !== -1 ? correctIdx : 0,
                hint: q.explanation || 'Think carefully about the core concept...'
              };
            });
            setQuestions(mapped);
            setMaterialTitle(data.material_title || 'Resonance Assessment');
          } else {
            // Backend returned empty quiz — use fallback
            setQuestions(fallbackQuiz);
            setMaterialTitle('Demo Assessment');
          }
        } else {
          setQuestions(fallbackQuiz);
          setMaterialTitle('Demo Assessment');
        }
      } catch (err) {
        setQuestions(fallbackQuiz);
        setFetchError('Using offline assessment data');
        setMaterialTitle('Offline Assessment');
      } finally {
        setLoading(false);
      }
    };
    fetchQuiz();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodeId]);

  useEffect(() => {
    if (timeLeft > 0 && !showResult && !loading) {
      const timer = setTimeout(() => setTimeLeft(timeLeft - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [timeLeft, showResult, loading]);

  const handleSubmit = async () => {
    if (questions.length === 0 || selectedOption === null) return;
    const current = questions[currentQuestion];
    if (selectedOption === current.correctAnswer) {
      const newScore = score + 1;
      setScore(newScore);
      setShowResult(true);

      // === MASTERY LOOPBACK: Persist score to Supabase ===
      try {
        const resonanceScore = Math.min(1.0, (newScore / questions.length) * 1.2);
        await fetch(`${API_URL}/mastery/update`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
            'X-Jules-Token': process.env.NEXT_PUBLIC_JULES_TOKEN || ''
          },
          body: JSON.stringify({
            student_id: token || 'anonymous',
            node_id: nodeId,
            score: resonanceScore
          })
        });
      } catch (err) {
        console.warn('Mastery sync failed (offline mode):', err);
      }

      setTimeout(() => {
        setShowResult(false);
        if (currentQuestion < questions.length - 1) {
          setCurrentQuestion(currentQuestion + 1);
          setSelectedOption(null);
          setTimeLeft(45);
        }
      }, 3000);
    } else {
      alert("Frequency misalignment detected. Try again.");
    }
  };

  if (loading) {
    return (
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#0df259] mx-auto mb-4"></div>
          <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#0df259]">Loading Assessment...</span>
        </div>
      </div>
    );
  }

  if (questions.length === 0) {
    return (
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center max-w-md">
          <span className="material-symbols-outlined text-[#0df259]/40 text-6xl mb-4 block">quiz</span>
          <h2 className="text-2xl font-bold mb-2">No Assessment Available</h2>
          <p className="text-white/40 mb-6">Upload course materials first to generate assessments.</p>
          <Link href="/student" className="px-6 py-3 bg-[#0df259]/10 border border-[#0df259]/30 rounded-xl text-[#0df259] text-xs font-bold uppercase tracking-widest">
            Return to ResoRoom
          </Link>
        </div>
      </div>
    );
  }

  const current = questions[currentQuestion];
  const progress = ((currentQuestion + 1) / questions.length) * 100;

  return (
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
          {fetchError && (
            <span className="text-[9px] font-bold text-yellow-500/70 uppercase tracking-widest">{fetchError}</span>
          )}
          <div className="flex items-center gap-3 bg-white/5 pl-2 pr-4 py-1.5 rounded-full border border-white/10 ring-1 ring-white/5">
            <div className="size-8 rounded-full bg-[#0df259]/20 flex items-center justify-center">
              <span className="material-symbols-outlined text-[#0df259] text-sm">person</span>
            </div>
            <span className="text-sm font-black tracking-tight">{user?.full_name || 'Scholar'}</span>
          </div>
        </div>
      </header>

      <main className="max-w-[1100px] mx-auto py-12 px-6 w-full relative z-10">
        {/* Dashboard Top Info */}
        <div className="grid grid-cols-12 gap-8 mb-12 items-end">
          <div className="col-span-8">
            <h1 className="text-4xl font-black mb-2 tracking-tighter">{materialTitle} <span className="text-[#0df259] font-light">#{String(currentQuestion + 1).padStart(2, '0')}</span></h1>
            <p className="text-white/50 text-lg font-medium tracking-tight">Node {nodeId} — Resonance Assessment Module</p>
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
            <span className="text-sm font-black text-[#0df259]">{Math.round(progress)}% Synchronized</span>
          </div>
          <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden p-0.5 border border-white/5">
            <div className="h-full bg-gradient-to-r from-[#0df259] to-[#00E5FF] rounded-full shadow-[0_0_15px_#0df259] transition-all duration-700" style={{ width: `${progress}%` }}></div>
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
                    SYNC_POINT {String(currentQuestion + 1).padStart(2, '0')} OF {String(questions.length).padStart(2, '0')}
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
                        {option.description && (
                          <p className={`text-xs mt-1 transition-colors ${selectedOption === idx ? 'text-[#0df259]/70' : 'text-slate-500'}`}>{option.description}</p>
                        )}
                      </div>
                    </label>
                  ))}
                </div>

                <div className="flex items-center justify-between mt-auto pt-8 border-t border-white/10">
                  <button 
                    onClick={() => { if (currentQuestion > 0) { setCurrentQuestion(currentQuestion - 1); setSelectedOption(null); setTimeLeft(45); }}}
                    disabled={currentQuestion === 0}
                    className="text-white/30 hover:text-[#0df259] flex items-center gap-2 text-xs font-black uppercase tracking-widest transition-all group disabled:opacity-30"
                  >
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
              <p className="text-[#0df259] text-2xl font-black tracking-[0.3em] uppercase">SYNC_NODE {String(currentQuestion + 1).padStart(2, '0')} SUCCESSFUL +150 XP</p>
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
            SCORE: {score}/{questions.length}
          </div>
        </div>
        <div>CORE_V_2.4.0_RESONANCE</div>
      </footer>
    </div>
  );
}

export default function StudentQuiz() {
  return (
    <Suspense fallback={
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#0df259] mx-auto mb-4"></div>
          <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#0df259]">Loading Assessment...</span>
        </div>
      </div>
    }>
      <QuizContent />
    </Suspense>
  );
}

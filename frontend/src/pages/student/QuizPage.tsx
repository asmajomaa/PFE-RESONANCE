import React, { useState, useEffect } from 'react';
import { useAuth } from '@/context/AuthContext';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '@/lib/api';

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

export default function QuizPage() {
  const { token, user } = useAuth();
  const [searchParams] = useSearchParams();
  const nodeId = searchParams.get('node') || '0';
  const nodeIdsParam = searchParams.get('node_ids') || '';
  const roomId = searchParams.get('id') || '';
  const sourceParam = searchParams.get('source') || '';

  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [selectedOption, setSelectedOption] = useState<number | null>(null);
  const [showResult, setShowResult] = useState(false);
  const [chatMessages, setChatMessages] = useState<{role: string, content: string}[]>([
    { role: 'system', content: 'Neural Companion Online. I am actively analyzing the source material. Request a hint if you need guidance.' }
  ]);
  const [timeLeft, setTimeLeft] = useState(45);
  const [score, setScore] = useState(0);
  const [materialTitle, setMaterialTitle] = useState('Resonance Assessment');
  const [isWrong, setIsWrong] = useState(false);
  // Real graph node ids this quiz covers — drives correct attempt attribution.
  const [attemptNodeIds, setAttemptNodeIds] = useState<number[]>([]);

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
        let data: any = null;
        if (sourceParam === 'published' && roomId) {
          try {
            const pubData = await api.get(`/published_content/${roomId}`, { token: token ?? undefined });
            if (pubData && pubData.quiz) data = pubData.quiz;
          } catch (e) {
            console.warn("Failed to fetch published from API", e);
          }
          if (!data) {
            const local = localStorage.getItem(`reso_published_quiz_${roomId}`);
            if (local) data = JSON.parse(local);
          }
        } else {
          const query = nodeIdsParam ? `?node_ids=${nodeIdsParam}` : '';
          data = await api.get(`/quiz/${nodeId}${query}`, { token: token ?? undefined });
        }
        
        // Resolve the REAL graph node ids this quiz covers, in priority order:
        // 1) ids echoed by the backend, 2) the node_ids URL param, 3) the path
        // node id if it's a real (non-'0') id. Never attribute to node 0/fallback.
        const resolveIds = (): number[] => {
          if (data && Array.isArray(data.node_ids) && data.node_ids.length > 0) {
            return data.node_ids.map((n: any) => parseInt(String(n), 10)).filter((n: number) => !isNaN(n));
          }
          if (nodeIdsParam) {
            return nodeIdsParam.split(',').map((n) => parseInt(n.trim(), 10)).filter((n) => !isNaN(n));
          }
          const single = parseInt(nodeId, 10);
          return !isNaN(single) && nodeId !== '0' ? [single] : [];
        };
        setAttemptNodeIds(resolveIds());

        if (data && data.questions && data.questions.length > 0) {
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
  }, [nodeId, roomId, sourceParam]);

  useEffect(() => {
    if (timeLeft > 0 && !showResult && !loading) {
      const timer = setTimeout(() => setTimeLeft(timeLeft - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [timeLeft, showResult, loading]);

  const handleSubmit = async () => {
    if (questions.length === 0 || selectedOption === null) return;
    const current = questions[currentQuestion];
    const isCorrect = selectedOption === current.correctAnswer;

    // === ATTEMPT LOOPBACK: record EVERY answer (right or wrong) against the REAL
    // graph node(s) so the teacher dashboard's per-concept wrong-answer rate /
    // status reflects reality. Skip entirely if we have no real node id (e.g.
    // offline fallback quiz) rather than polluting a phantom node. ===
    if (attemptNodeIds.length > 0) {
      try {
        await Promise.all(attemptNodeIds.map((nid) =>
          api.post('/attempt', {
            student_id: user?.email || 'anonymous',
            node_id: String(nid),
            correct: isCorrect,
            room_id: roomId || undefined,
          }, { token: token ?? undefined })
        ));
      } catch (err) {
        console.warn('Attempt sync failed (offline mode):', err);
      }
    }

    if (isCorrect) {
      const newScore = score + 1;
      setScore(newScore);
      setShowResult(true);

      // === MASTERY LOOPBACK: Persist cumulative BKT mastery on success. ===
      // Attribute mastery to the REAL graph concept(s) — the same ids used for
      // /attempt — not the URL `node` param, which is '0' for graph-launched
      // multi-node quizzes (that would record mastery against a phantom node 0
      // and leave /gaps + /recommended_path blind to what was actually practiced).
      if (attemptNodeIds.length > 0) {
        try {
          const resonanceScore = Math.min(1.0, (newScore / questions.length) * 1.2);
          await Promise.all(attemptNodeIds.map((nid) =>
            api.post('/mastery/update', {
              student_id: user?.email || 'anonymous',
              node_id: String(nid),
              score: resonanceScore
            }, { token: token ?? undefined })
          ));
        } catch (err) {
          console.warn('Mastery sync failed (offline mode):', err);
        }
      }

      setTimeout(() => {
        setShowResult(false);
        if (currentQuestion < questions.length - 1) {
          setCurrentQuestion(currentQuestion + 1);
          setSelectedOption(null);
          setTimeLeft(45);
          setChatMessages([{ role: 'system', content: `Sync point ${currentQuestion + 1} established. Awaiting input for next node.` }]);
        }
      }, 3000);
    } else {
      setIsWrong(true);
      setTimeout(() => setIsWrong(false), 500);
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
          <Link to="/student" className="px-6 py-3 bg-[#0df259]/10 border border-[#0df259]/30 rounded-xl text-[#0df259] text-xs font-bold uppercase tracking-widest">
            Return to ResoRoom
          </Link>
        </div>
      </div>
    );
  }

  const current = questions[currentQuestion];
  const progress = ((currentQuestion + 1) / questions.length) * 100;

  return (
    <div className="font-display bg-[#111117] text-white min-h-screen flex flex-col relative overflow-y-auto">
      {/* Background Gradient */}
      <div className="absolute inset-0 z-0 bg-[radial-gradient(circle_at_center,_#183422_0%,_#111117_100%)]"></div>

      {/* Header */}
      <header className="flex items-center justify-between border-b border-white/10 px-10 py-5 bg-[#111117]/80 backdrop-blur-md sticky top-0 z-50">
        <Link to="/" className="flex items-center gap-4 cursor-pointer group">
          <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
            <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
          </div>
          <span className="font-headline font-extrabold text-xl tracking-tight text-white uppercase drop-shadow-[0_0_8px_rgba(76,174,84,0.4)]">
            Resonance <span className="text-primary text-glow-primary">Engine</span>
          </span>
        </Link>
        <div className="flex flex-1 justify-center">
          <nav className="flex items-center gap-10">
            <span className="text-[#0df259] text-sm font-black border-b-2 border-[#0df259] pb-1 uppercase tracking-widest">Active Assessment</span>
            <Link to="/student" className="text-white/60 hover:text-[#0df259] text-sm font-bold transition-colors uppercase tracking-widest">Library</Link>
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

      <main className="flex-1 flex overflow-hidden w-full relative z-10 p-6 gap-8 max-w-[1600px] mx-auto">
        
        {/* LEFT PANE: Neural Companion (NotebookLM style) */}
        <div className="hidden lg:flex w-[400px] flex-col glass-panel rounded-[2rem] border-white/10 overflow-hidden shadow-2xl relative">
            <div className="p-6 border-b border-white/10 bg-black/40 flex items-center gap-4">
              <span className="material-symbols-outlined text-[#0df259]">memory_alt</span>
              <h2 className="font-black tracking-widest uppercase text-white/80 text-xs">Neural Companion</h2>
            </div>
            
            <div className="flex-1 p-6 overflow-y-auto custom-scrollbar flex flex-col gap-6">
              {chatMessages.map((msg, i) => (
                <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div className={`max-w-[90%] p-4 rounded-2xl ${msg.role === 'user' ? 'bg-[#0df259]/20 border border-[#0df259]/30 text-white rounded-br-none' : 'bg-white/5 border border-white/10 text-white/80 rounded-bl-none'}`}>
                     {msg.role === 'system' && <span className="text-[#0df259] text-[9px] font-black uppercase tracking-widest block mb-2">System AI</span>}
                     <p className="text-xs leading-relaxed">{msg.content}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="p-4 border-t border-white/10 bg-black/20">
              <button 
                onClick={() => {
                  setChatMessages(prev => [
                    ...prev,
                    { role: 'user', content: 'Can you provide a hint for the current question?' },
                    { role: 'system', content: current.hint }
                  ]);
                }}
                className="w-full py-4 bg-[#0df259]/10 hover:bg-[#0df259]/20 border border-[#0df259]/30 rounded-xl text-[#0df259] text-[10px] font-black uppercase tracking-widest transition-all flex items-center justify-center gap-2"
              >
                <span className="material-symbols-outlined text-sm">lightbulb</span>
                Extract Memory Fragment
              </button>
            </div>
        </div>

        {/* RIGHT PANE: The Quiz */}
        <div className="flex-1 flex flex-col overflow-y-auto custom-scrollbar pb-10 px-4">
          {/* Dashboard Top Info */}
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-6 mb-10">
            <div>
              <h1 className="text-4xl font-black mb-2 tracking-tighter">{materialTitle} <span className="text-[#0df259] font-light">#{String(currentQuestion + 1).padStart(2, '0')}</span></h1>
              <p className="text-white/50 text-sm font-medium tracking-tight">Node {nodeId} — Resonance Assessment Module</p>
            </div>
            <div className="flex justify-start md:justify-end">
              <div className="flex gap-4 glass-panel p-4 rounded-2xl border-[#0df259]/30 shadow-[0_0_20px_rgba(13,242,89,0.15)]">
                <div className="flex flex-col items-center">
                  <div className="text-xl font-black text-[#0df259] tabular-nums">00</div>
                  <div className="text-[9px] uppercase font-black tracking-[0.2em] text-white/40">Min</div>
                </div>
                <div className="text-xl font-black text-[#0df259] self-center pb-3">:</div>
                <div className="flex flex-col items-center">
                  <div className="text-xl font-black text-[#0df259] tabular-nums">{timeLeft < 10 ? `0${timeLeft}` : timeLeft}</div>
                  <div className="text-[9px] uppercase font-black tracking-[0.2em] text-white/40">Sec</div>
                </div>
                <div className="ml-2 pl-3 border-l border-white/10 flex items-center">
                  <span className={`material-symbols-outlined text-[#0df259] text-xl ${timeLeft < 10 ? 'animate-ping' : 'animate-pulse'}`}>timer</span>
                </div>
              </div>
            </div>
          </div>

          {/* Progress Indicator */}
          <div className="mb-10">
            <div className="flex justify-between items-center mb-3">
              <span className="text-[10px] font-black tracking-[0.3em] uppercase text-white/40 font-display">Resonance Integrity</span>
              <span className="text-xs font-black text-[#0df259]">{Math.round(progress)}% Synchronized</span>
            </div>
            <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden p-0.5 border border-white/5">
              <div className="h-full bg-gradient-to-r from-[#0df259] to-[#00E5FF] rounded-full shadow-[0_0_15px_#0df259] transition-all duration-700" style={{ width: `${progress}%` }}></div>
            </div>
          </div>

          {/* Central Quiz Container */}
          <div className={`relative group ${isWrong ? 'animate-shake' : ''} flex-1 flex flex-col`}>
            <div className={`glass-panel rounded-[2.5rem] p-10 flex-1 flex flex-col relative border shadow-2xl transition-all duration-300 ${isWrong ? 'border-red-500/50 bg-red-500/5' : 'border-white/10'}`}>
              <div className="mb-8">
                <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#0df259]/10 border border-[#0df259]/20 text-[#0df259] text-[9px] font-black uppercase tracking-widest mb-6 translate-y-0 group-hover:-translate-y-1 transition-transform">
                  <span className="size-2 rounded-full bg-[#0df259] animate-pulse shadow-[0_0_8px_#0df259]"></span>
                  SYNC_POINT {String(currentQuestion + 1).padStart(2, '0')} OF {String(questions.length).padStart(2, '0')}
                </div>
                <h2 className="text-2xl font-black leading-tight tracking-tight text-white mb-2">
                   {current.question}
                </h2>
              </div>

              <div className="flex flex-col gap-4 mb-10">
                {current.options.map((option, idx) => (
                  <label 
                    key={idx}
                    className={`flex items-center gap-5 rounded-[1.5rem] border p-5 cursor-pointer transition-all duration-300 relative overflow-hidden group/option
                    ${selectedOption === idx ? 'border-[#0df259] bg-[#0df259]/10 ring-1 ring-[#0df259]/30' : 'border-white/10 bg-white/5 hover:border-[#0df259]/40 hover:bg-white/10'}`}
                    onClick={() => setSelectedOption(idx)}
                  >
                    <div className={`size-5 rounded-full border-2 flex items-center justify-center transition-all duration-300
                      ${selectedOption === idx ? 'border-[#0df259] bg-[#0df259]' : 'border-white/20 group-hover/option:border-[#0df259]/50'}`}>
                       {selectedOption === idx && <span className="material-symbols-outlined text-[#111117] text-xs font-black">check</span>}
                    </div>
                    <div className="flex grow flex-col relative z-10">
                      <p className={`text-sm font-black transition-colors ${selectedOption === idx ? 'text-white' : 'text-slate-200'}`}>{option.title}</p>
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
                  className="text-white/30 hover:text-[#0df259] flex items-center gap-2 text-[10px] font-black uppercase tracking-widest transition-all group disabled:opacity-30"
                >
                  <span className="material-symbols-outlined text-base group-hover:-translate-x-1 transition-transform">arrow_back</span>
                  Previous Node
                </button>
                <button 
                  onClick={handleSubmit}
                  disabled={selectedOption === null}
                  className={`px-10 py-4 rounded-2xl font-black text-xs uppercase tracking-[0.2em] transition-all flex items-center gap-3 shadow-2xl
                    ${selectedOption === null ? 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none' : 'bg-[#0df259] text-[#111117] hover:scale-105 active:scale-95 shadow-[#0df259]/30'}`}
                >
                  Establish Sync
                  <span className="material-symbols-outlined font-black text-lg">bolt</span>
                </button>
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

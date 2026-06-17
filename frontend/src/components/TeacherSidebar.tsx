import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';

export default function TeacherSidebar() {
  const location = useLocation();
  const pathname = location.pathname;
  const { user } = useAuth();
  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

  // Real "AI Resonance Alert" — surfaces the lowest-mastery class from live analytics.
  const [alert, setAlert] = useState<string>('Analysing class resonance…');
  useEffect(() => {
    fetch(`${API_URL}/analytics/classes`)
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (!d || !d.has_data || !(d.classes || []).length) {
          setAlert('No class activity yet — upload material and enrol students to see resonance.');
          return;
        }
        const withData = d.classes.filter((c: any) => c.resonance_score != null);
        if (!withData.length) { setAlert('Classes created — awaiting student progress data.'); return; }
        const weakest = withData.reduce((a: any, b: any) => (b.resonance_score < a.resonance_score ? b : a));
        if (weakest.resonance_score < 50) {
          setAlert(`Class resonance low in "${weakest.title}" (${weakest.resonance_score}%). Broadcast a review recommended.`);
        } else {
          setAlert(`All classes resonating well (lowest: "${weakest.title}" at ${weakest.resonance_score}%).`);
        }
      })
      .catch(() => setAlert('Resonance analytics unavailable (engine offline).'));
  }, [API_URL]);

  return (
    <aside className="hidden md:flex flex-col w-72 bg-black/20 border-r border-white/5 relative z-20 backdrop-blur-xl sticky top-0 h-screen">
      <div className="flex flex-col h-full py-8">
        {/* Logo Branding */}
        <Link to="/" className="flex items-center gap-4 px-8 mb-10 cursor-pointer group">
          <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
            <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
          </div>
          <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
        </Link>

        {/* Navigation */}
        <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname === '/teacher' ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            to="/teacher"
          >
            <span className="material-symbols-outlined text-[20px]">dashboard</span>
            <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
          </Link>
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname.startsWith('/teacher/resoclasses') ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            to="/teacher/resoclasses"
          >
            <span className="material-symbols-outlined text-[20px]">school</span>
            <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
          </Link>
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname === '/teacher/statistics' ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            to="/teacher/statistics"
          >
            <span className="material-symbols-outlined text-[20px]">monitoring</span>
            <span className="text-xs font-bold uppercase tracking-widest">Analytics</span>
          </Link>
        </nav>

        {/* AI Insight Panel */}
        <div className="px-6 mb-6">
          <div className="glass-panel p-4 rounded-xl border-primary/20 bg-primary/5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-[9px] font-black uppercase tracking-widest text-primary opacity-60">AI Resonance Alert</h3>
              <span className="flex h-1.5 w-1.5 rounded-full bg-primary animate-pulse"></span>
            </div>
            <p className="text-[10px] leading-relaxed text-white/70 font-medium">{alert}</p>
          </div>
        </div>

        {/* Sidebar Profile — Display Only */}
        <div className="px-6 mt-auto pt-6">
          <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4">
            <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
              <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
            </div>
            <div className="flex flex-col min-w-0">
              <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Dr. Aris Thorne'}</span>
              <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Faculty Lead</span>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}

'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useAuth } from '../context/AuthContext';

export default function TeacherSidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <aside className="hidden md:flex flex-col w-72 bg-black/20 border-r border-white/5 relative z-20 backdrop-blur-xl sticky top-0 h-screen">
      <div className="flex flex-col h-full py-8">
        {/* Logo Branding */}
        <Link href="/" className="flex items-center gap-4 px-8 mb-10 cursor-pointer group">
          <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.2)] group-hover:border-primary/40 transition-all">
            <span className="material-symbols-outlined text-primary text-2xl animate-float">blur_on</span>
          </div>
          <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
        </Link>

        {/* Navigation */}
        <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname === '/teacher' ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            href="/teacher"
          >
            <span className="material-symbols-outlined text-[20px]">dashboard</span>
            <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
          </Link>
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname.startsWith('/teacher/resoclasses') ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            href="/teacher/resoclasses"
          >
            <span className="material-symbols-outlined text-[20px]">school</span>
            <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
          </Link>
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname === '/teacher/statistics' ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            href="/teacher/statistics"
          >
            <span className="material-symbols-outlined text-[20px]">monitoring</span>
            <span className="text-xs font-bold uppercase tracking-widest">Analytics</span>
          </Link>
          <Link 
            className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname === '/teacher/neural-map' ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} 
            href="/teacher/neural-map"
          >
            <span className="material-symbols-outlined text-[20px]">hub</span>
            <span className="text-xs font-bold uppercase tracking-widest">Neural Map</span>
          </Link>
        </nav>

        {/* AI Insight Panel */}
        <div className="px-6 mb-6">
          <div className="glass-panel p-4 rounded-xl border-primary/20 bg-primary/5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-[9px] font-black uppercase tracking-widest text-primary opacity-60">AI Resonance Alert</h3>
              <span className="flex h-1.5 w-1.5 rounded-full bg-primary animate-pulse"></span>
            </div>
            <p className="text-[10px] leading-relaxed text-white/70 font-medium">Class resonance dropping in "Quantum Study". Broadcast update recommended.</p>
          </div>
        </div>

        {/* Sidebar Profile */}
        <div className="px-6 absolute bottom-0 left-0 w-full p-6">
          <div onClick={logout} className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-red-500/10 hover:border-red-500/20 transition-all duration-300 cursor-pointer group">
            <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20 group-hover:border-red-500/40">
              <span className="material-symbols-outlined text-primary text-xl group-hover:text-red-500 transition-colors">account_circle</span>
            </div>
            <div className="flex flex-col min-w-0">
              <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Dr. Aris Thorne'}</span>
              <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70 group-hover:text-red-500 transition-colors">Logout Session</span>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}

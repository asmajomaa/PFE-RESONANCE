"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";
import { useAuth } from "../../context/AuthContext";
import TeacherSidebar from "../../components/TeacherSidebar";

export default function NewResoclassPage() {
  const { user, logout } = useAuth();
  const [className, setClassName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [inviteCode, setInviteCode] = useState("");
  const [createdRoom, setCreatedRoom] = useState<any>(null);
  const router = useRouter();

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  // Parallax effect for immersive background
  useEffect(() => {
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  const handleSubmit = async () => {
    if (!className) return;
    
    setIsSubmitting(true);
    
    try {
      const res = await fetch(`${API_URL}/room/create`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: className,
          description: `Resoclass created with key ${className}`,
          teacher_id: "default-teacher"
        })
      });
      
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      
      const data = await res.json();
      const room = data.room;
      
      // Save to localStorage for frontend cache
      const saved = localStorage.getItem('reso_classes');
      const classes = saved ? JSON.parse(saved) : [];
      classes.push({
        id: room.id,
        title: className,
        invite_code: room.invite_code,
        img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop"
      });
      localStorage.setItem('reso_classes', JSON.stringify(classes));
      
      setInviteCode(room.invite_code);
      setCreatedRoom(room);
    } catch (err) {
      console.warn("Backend room creation failed, falling back to local creation:", err);
      
      // LOCAL FALLBACK
      const mockInvite = Math.random().toString(36).substring(2, 8).toUpperCase();
      const mockRoom = {
        id: 'local-' + Date.now(),
        title: className,
        invite_code: mockInvite,
        img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop"
      };

      const saved = localStorage.getItem('reso_classes');
      const classes = saved ? JSON.parse(saved) : [];
      classes.push(mockRoom);
      localStorage.setItem('reso_classes', JSON.stringify(classes));
      
      setInviteCode(mockInvite);
      setCreatedRoom(mockRoom);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      {/* Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        {/* SideNavBar */}
          <TeacherSidebar />

        {/* Main Workspace */}
        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
          {/* TopAppBar */}
          <header className="sticky top-0 w-full z-50 header-glass">
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end">
              <div className="flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* Dashboard Content */}
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1000px] mx-auto">
              {/* Access Portal Area */}
              <div className="flex flex-col items-center justify-center min-h-[60vh] text-center">
                {/* Portal Header */}
                <div className="mb-12 animate-float">
                  <div className="w-24 h-24 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center mx-auto mb-8 shadow-[0_0_50px_rgba(76,174,84,0.15)]">
                    <span className="material-symbols-outlined text-5xl text-primary">vpn_key</span>
                  </div>
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-4">
                    <span className="font-light">Create </span>
                    <span className="text-primary font-bold">Resoclass</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-md mx-auto opacity-80">
                    Enter your unique neural resonance key to decrypt and initialize the learning sequence.
                  </p>
                </div>

                {/* Access Input Card */}
                <div className="glass-panel rounded-3xl p-1 md:p-2 border-white/10 shadow-2xl w-full max-w-xl">
                  <div className="bg-black/40 rounded-[1.25rem] p-8 md:p-12 space-y-8">
                    <div className="space-y-4">
                      <label className="text-[10px] font-black text-primary uppercase tracking-[0.3em] block text-left ml-2">Authentication Key</label>
                      <div className="relative group">
                        <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-white/30 group-focus-within:text-primary transition-colors">key</span>
                        <input 
                          className="w-full bg-white/5 rounded-2xl px-16 py-6 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-xl font-mono tracking-widest text-white placeholder:text-white/10 backdrop-blur-md outline-none" 
                          placeholder="XXXX-XXXX-XXXX-XXXX" 
                          type="text" 
                          value={className}
                          onChange={(e) => setClassName(e.target.value)}
                        />
                      </div>
                    </div>
                    <button 
                      onClick={handleSubmit}
                      disabled={!className || isSubmitting}
                      className="w-full py-6 bg-primary hover:bg-primary-dim text-on-primary rounded-2xl font-black uppercase tracking-[0.4em] text-sm shadow-[0_10px_40px_-10px_rgba(76,174,84,0.5)] transition-all duration-300 hover:-translate-y-1 flex items-center justify-center gap-3 disabled:opacity-50"
                    >
                      <span className="material-symbols-outlined text-xl">{isSubmitting ? 'sync' : 'lock_open'}</span>
                      {isSubmitting ? 'Initializing...' : 'create Resoclass'}
                    </button>
                  </div>
                </div>

                {/* Secondary Actions */}
                <div className="mt-12 flex flex-col sm:flex-row items-center gap-8">
                  <button className="group flex items-center gap-2 text-[11px] font-black text-white/40 hover:text-primary uppercase tracking-[0.2em] transition-colors">
                    <span className="material-symbols-outlined text-lg">contact_support</span>
                    Request Access Key
                  </button>
                  <div className="hidden sm:block h-4 w-px bg-white/10"></div>
                  <button className="group flex items-center gap-2 text-[11px] font-black text-white/40 hover:text-white uppercase tracking-[0.2em] transition-colors">
                    <span className="material-symbols-outlined text-lg">help_outline</span>
                    Key Validation Guide
                  </button>
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>

      {/* Invite Code Success Modal (Integrated into the UI) */}
      {createdRoom && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-sm">
          <div className="glass-panel rounded-[2rem] border-white/10 p-12 max-w-md w-full mx-4 text-center relative overflow-hidden">
            <div className="absolute -top-16 -right-16 w-48 h-48 bg-primary/20 blur-[80px] rounded-full"></div>
            <div className="relative z-10">
              <div className="w-16 h-16 rounded-2xl bg-primary/20 flex items-center justify-center mx-auto mb-6 border border-primary/30">
                <span className="material-symbols-outlined text-primary text-3xl">check_circle</span>
              </div>
              <h2 className="text-2xl font-headline font-bold text-white mb-2">Room Created!</h2>
              <p className="text-on-surface-variant text-sm mb-8">Share this invite code with your students:</p>
              <div className="bg-black/40 rounded-2xl p-6 border border-primary/30 mb-8">
                <p className="text-4xl font-mono font-black text-primary tracking-[0.5em]">{inviteCode}</p>
              </div>
              <div className="flex gap-4 justify-center">
                <button
                  onClick={() => { navigator.clipboard.writeText(inviteCode); }}
                  className="px-6 py-3 bg-white/5 border border-white/10 rounded-xl text-xs font-bold uppercase tracking-widest text-white hover:bg-white/10 transition-all"
                >
                  <span className="flex items-center gap-2">
                    <span className="material-symbols-outlined text-sm">content_copy</span>
                    Copy Code
                  </span>
                </button>
                <button
                  onClick={() => router.push('/teacher')}
                  className="px-6 py-3 bg-primary rounded-xl text-xs font-bold uppercase tracking-widest text-on-primary hover:shadow-[0_0_30px_rgba(76,174,84,0.4)] transition-all"
                >
                  Go to Dashboard
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Resonance Node Status Bar */}
      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className="w-2.5 h-2.5 rounded-full bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse"></div>
          <span className="text-[11px] uppercase tracking-[0.25em] font-black text-primary">Engine Online</span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: 14</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
        </div>
      </div>
    </div>
  );
}

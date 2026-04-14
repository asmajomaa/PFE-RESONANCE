"use client";

import React, { useEffect } from "react";
import Link from "next/link";

export default function LoginPage() {
  // Parallax effect logic from the user's code
  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
        const moveX = (e.clientX - window.innerWidth / 2) * 0.005;
        const moveY = (e.clientY - window.innerHeight / 2) * 0.005;
        const bg = document.querySelector('.bg-3d-network') as HTMLElement;
        if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px) scale(1.05)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen flex flex-col relative items-center overflow-x-hidden font-['Manrope']">
      {/* Immersive Background Layer */}
      <div className="fixed inset-0 bg-3d-network -z-20 scale-105"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      {/* Transparent Header */}
      <header className="w-full flex justify-between items-center z-50 pt-8 px-6 md:px-16 bg-transparent">
        <Link href="/" className="flex items-center gap-3 group cursor-pointer">
          <span className="material-symbols-outlined text-primary text-3xl animate-float">blur_on</span>
          <span className="text-xl font-black tracking-[0.3em] text-white font-headline drop-shadow-[0_0_12px_rgba(76,174,84,0.5)] uppercase">Resonance</span>
        </Link>
        <nav className="hidden lg:flex items-center gap-10 ml-12">
            <span className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/50 hover:text-primary transition-all cursor-pointer">Product</span>
            <span className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/50 hover:text-primary transition-all cursor-pointer">Solutions</span>
            <span className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/50 hover:text-primary transition-all cursor-pointer">Pricing</span>
        </nav>
        <button className="px-6 py-2.5 border border-primary/40 rounded-full text-[10px] font-bold uppercase tracking-[0.25em] text-primary hover:bg-primary hover:text-on-primary transition-all shadow-lg shadow-primary/10">
            Get Access
        </button>
      </header>

      {/* Main Content */}
      <main className="flex-1 flex flex-col items-center justify-center p-6 relative z-10 w-full">
        <div className="glass-panel w-full max-w-[480px] rounded-3xl p-10 md:p-12 relative overflow-hidden">
          {/* Subtle internal glow */}
          <div className="absolute -top-24 -right-24 w-64 h-64 bg-primary/10 rounded-full blur-[80px] pointer-events-none"></div>
          
          <div className="text-center mb-10">
            <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-white/5 border border-white/10 text-primary text-[10px] font-bold uppercase tracking-[0.25em] mb-6">
              <span className="material-symbols-outlined text-sm" style={{ fontVariationSettings: "'FILL' 1" }}>verified_user</span>
              System Protocol Ready
            </div>
            <h1 className="text-white text-4xl md:text-5xl font-headline font-extralight tracking-tighter leading-none mb-3">
              Initialize <span className="font-extrabold text-glow-primary text-primary">Connection</span>
            </h1>
            <p className="text-on-surface-variant text-sm font-light opacity-70 max-w-xs mx-auto">Sync your neural interface with the pedagogical engine.</p>
          </div>

          <form className="space-y-6">
            <div className="group relative">
              <label className="block text-[10px] font-bold uppercase tracking-[0.25em] text-on-surface/40 group-focus-within:text-primary mb-2 transition-colors">Teacher Identification</label>
              <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3 text-xl font-light">alternate_email</span>
                <input required className="w-full bg-transparent border-none py-3 px-0 text-on-surface placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" placeholder="faculty@resonance.ai" type="email" />
              </div>
            </div>

            <div className="group relative">
              <div className="flex justify-between items-center mb-2">
                <label className="block text-[10px] font-bold uppercase tracking-[0.25em] text-on-surface/40 group-focus-within:text-primary transition-colors">Security Key</label>
                <button type="button" className="text-[10px] font-bold uppercase tracking-[0.25em] text-primary/70 hover:text-primary transition-colors">Vault Recovery</button>
              </div>
              <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3 text-xl font-light">lock_open</span>
                <input required className="w-full bg-transparent border-none py-3 px-0 text-on-surface placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" placeholder="••••••••" type="password" />
              </div>
            </div>

            <button className="group relative w-full overflow-hidden rounded-xl bg-primary px-8 py-4 transition-all hover:scale-[1.01] active:scale-[0.98] mt-4 shadow-lg shadow-primary/20" type="submit">
              <div className="absolute inset-0 bg-gradient-to-r from-primary via-primary-dim to-primary opacity-0 group-hover:opacity-100 transition-opacity duration-500"></div>
              <span className="relative flex items-center justify-center gap-3 text-on-primary font-black uppercase tracking-[0.25em] text-xs">
                  Establish Connection
                  <span className="material-symbols-outlined text-lg">bolt</span>
              </span>
            </button>
          </form>

          <footer className="mt-8 text-center border-t border-white/5 pt-6">
            <p className="text-[10px] font-bold uppercase tracking-[0.15em] text-on-surface/30">
              Secured Academic Gateway
            </p>
          </footer>
        </div>
      </main>

      {/* Bottom Metadata & Ticker */}
      <div className="w-full relative z-20">
        <div className="w-full overflow-hidden bg-black/40 backdrop-blur-sm border-y border-white/5 h-12 flex items-center">
          <div className="ticker-content flex items-center gap-16 px-6">
            <div className="flex items-center gap-2.5 text-[9px] font-bold text-primary/60 uppercase tracking-[0.25em]">
              <span className="size-1.5 rounded-full bg-primary animate-pulse"></span>
              Node-772 Connected
            </div>
            <div className="flex items-center gap-2.5 text-[9px] font-bold text-secondary/60 uppercase tracking-[0.25em]">
              <span className="size-1.5 rounded-full bg-secondary"></span>
              Data Stream: Multimodal AI-v4
            </div>
            <div className="flex items-center gap-2.5 text-[9px] font-bold text-purple-400/60 uppercase tracking-[0.25em]">
              <span className="size-1.5 rounded-full bg-purple-500"></span>
              Pattern Sync: 99.8% Efficiency
            </div>
            <div className="flex items-center gap-2.5 text-[9px] font-bold text-on-surface/30 uppercase tracking-[0.25em]">
              <span className="size-1.5 rounded-full bg-white/20"></span>
              Latency: 12ms (Standard)
            </div>
          </div>
        </div>

        <footer className="py-8 px-6 text-center bg-black/60 border-t border-white/5">
          <div className="flex flex-wrap justify-center gap-10 mb-5">
            <button className="text-[9px] font-bold text-on-surface/30 hover:text-white transition-colors uppercase tracking-[0.3em]">Protocol Terms</button>
            <button className="text-[9px] font-bold text-on-surface/30 hover:text-white transition-colors uppercase tracking-[0.3em]">Privacy Layer</button>
            <button className="text-[9px] font-bold text-on-surface/30 hover:text-white transition-colors uppercase tracking-[0.3em]">Network Support</button>
          </div>
          <p className="text-[9px] text-on-surface/20 font-bold uppercase tracking-[0.4em]">© 2024 Resonance Architecture. Core Version 2.4.0</p>
        </footer>
      </div>
    </div>
  );
}

"use client";

import React, { useEffect } from 'react';
import Link from 'next/link';

export default function LandingPage() {
  useEffect(() => {
    // Subtle mouse move effect for background parallax
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.005;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.005;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px) scale(1.05)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  return (
    <div className="text-on-surface selection:bg-primary/30 selection:text-primary overflow-hidden">
      {/* Fixed Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20 scale-105"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      {/* TopAppBar */}
      <header className="fixed top-0 w-full z-50 bg-black/20 backdrop-blur-xl border-t border-white/5 border-b border-white/5 shadow-2xl">
        <div className="flex justify-between items-center px-8 md:px-16 py-5 max-w-[1440px] mx-auto w-full">
          <div className="flex items-center gap-12">
            <Link href="/" className="flex items-center gap-2 cursor-pointer group">
              <span className="material-symbols-outlined text-primary text-3xl animate-float" data-icon="blur_on">blur_on</span>
              <span className="text-xl font-black tracking-[0.3em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)]">RESONANCE</span>
            </Link>
            <nav className="hidden lg:flex items-center gap-10">
              <Link className="group relative text-xs font-bold uppercase tracking-widest text-on-surface/70 hover:text-white transition-all" href="#">
                Platform
                <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-1 h-1 bg-primary rounded-full opacity-0 group-hover:opacity-100 transition-all shadow-[0_0_8px_#4CAE54]"></span>
              </Link>
              <Link className="group relative text-xs font-bold uppercase tracking-widest text-on-surface/70 hover:text-white transition-all" href="#">
                Engine
                <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-1 h-1 bg-primary rounded-full opacity-0 group-hover:opacity-100 transition-all shadow-[0_0_8px_#4CAE54]"></span>
              </Link>
              <Link className="group relative text-xs font-bold uppercase tracking-widest text-on-surface/70 hover:text-white transition-all" href="#">
                Research
                <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-1 h-1 bg-primary rounded-full opacity-0 group-hover:opacity-100 transition-all shadow-[0_0_8px_#4CAE54]"></span>
              </Link>
            </nav>
          </div>
          <div className="flex items-center">
            <Link href="/login" className="relative group">
              <div className="absolute -inset-0.5 bg-primary rounded-full blur opacity-30 group-hover:opacity-60 transition duration-500 animate-pulse"></div>
              <div className="relative bg-primary hover:bg-primary-dim text-on-primary px-8 py-2.5 rounded-full font-bold text-sm tracking-widest uppercase transition-all flex items-center gap-2">
                <span>Get Access</span>
                <span className="material-symbols-outlined text-sm font-bold">arrow_forward</span>
              </div>
            </Link>
          </div>
        </div>
      </header>

      <main className="snap-container relative">
        {/* Hero Section */}
        <section className="snap-section min-h-screen flex flex-col items-center justify-center text-center px-6">
          <div className="animate-fade-in-up" style={{ animationDelay: '0.1s' }}>
            <span className="inline-block px-4 py-1.5 glass-panel rounded-full text-xs font-bold tracking-[0.2em] text-primary uppercase mb-8 border-primary/20">
              Pioneering the Digital Observatory
            </span>
          </div>
          <h1 className="text-6xl md:text-8xl font-headline font-extralight tracking-tighter text-on-surface mb-8 leading-[1] max-w-4xl animate-fade-in-up" style={{ animationDelay: '0.2s' }}>
            Resonate with <br />
            <span className="bg-gradient-to-r from-primary via-white to-secondary bg-clip-text text-transparent font-extrabold drop-shadow-sm">Knowledge</span>
          </h1>
          <p className="text-on-surface-variant max-w-2xl mx-auto mb-12 leading-relaxed font-light text-xl animate-fade-in-up" style={{ animationDelay: '0.3s' }}>
            Mapping pedagogical connections with an AI engine designed to illuminate complex insights. Experience learning at the speed of thought.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 w-full max-w-md mx-auto animate-fade-in-up" style={{ animationDelay: '0.4s' }}>
            <button className="flex-1 py-4 bg-primary text-on-primary rounded-xl font-bold text-base hero-glow hover:scale-[1.02] active:scale-95 transition-all">
              Launch Observatory
            </button>
            <Link href="/login" className="flex-1 py-4 glass-panel text-white border border-white/10 rounded-xl font-bold text-base hover:bg-white/10 transition-all text-center">
              Access Engine
            </Link>
          </div>
        </section>

        {/* Features Section */}
        <section className="snap-section min-h-screen flex items-center px-6 relative overflow-hidden">
          {/* Dedicated background for this section with network glow */}
          <div className="absolute inset-0 features-overlay-bg opacity-40 mix-blend-screen pointer-events-none -z-10"></div>
          <div className="absolute inset-0 bg-gradient-to-b from-surface via-transparent to-surface pointer-events-none -z-10"></div>
          <div className="max-w-6xl mx-auto w-full py-12">
            <div className="text-center mb-16">
              <h2 className="text-5xl md:text-7xl font-headline font-black tracking-tighter text-white mb-6 uppercase">
                Future of <span className="text-transparent bg-clip-text bg-gradient-to-r from-primary to-secondary">Orchestration</span>
              </h2>
              <div className="flex items-center justify-center gap-4">
                <div className="w-16 h-[2px] bg-primary/40"></div>
                <div className="w-2 h-2 rounded-full bg-primary animate-pulse"></div>
                <div className="w-16 h-[2px] bg-primary/40"></div>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
              {/* Feature Card 1 */}
              <div className="group hover-lift glass-panel p-10 rounded-2xl flex flex-col h-full border-white/10">
                <div className="bg-primary/10 w-14 h-14 rounded-xl flex items-center justify-center text-primary mb-8 group-hover:scale-110 transition-transform shadow-[0_0_20px_rgba(76,174,84,0.1)]">
                  <span className="material-symbols-outlined text-3xl" data-icon="hub">hub</span>
                </div>
                <h3 className="text-xl font-headline font-bold text-white mb-4 tracking-tight group-hover:text-primary transition-colors">AI Concept Mapping</h3>
                <p className="text-on-surface-variant leading-relaxed text-[0.95rem] font-medium opacity-90">Visualize the neural connections between disparate academic disciplines in high-fidelity 3D environments, revealing hidden patterns in complex curricula.</p>
              </div>
              {/* Feature Card 2 */}
              <div className="group hover-lift glass-panel p-10 rounded-2xl flex flex-col h-full border-white/10">
                <div className="bg-primary/10 w-14 h-14 rounded-xl flex items-center justify-center text-primary mb-8 group-hover:scale-110 transition-transform shadow-[0_0_20px_rgba(76,174,84,0.1)]">
                  <span className="material-symbols-outlined text-3xl" data-icon="query_stats">query_stats</span>
                </div>
                <h3 className="text-xl font-headline font-bold text-white mb-4 tracking-tight group-hover:text-primary transition-colors">Class Insights</h3>
                <p className="text-on-surface-variant leading-relaxed text-[0.95rem] font-medium opacity-90">Synthetic monitoring of student engagement patterns to optimize classroom resonance dynamically, ensuring no student falls behind the collective curve.</p>
              </div>
              {/* Feature Card 3 */}
              <div className="group hover-lift glass-panel p-10 rounded-2xl flex flex-col h-full border-white/10">
                <div className="bg-primary/10 w-14 h-14 rounded-xl flex items-center justify-center text-primary mb-8 group-hover:scale-110 transition-transform shadow-[0_0_20px_rgba(76,174,84,0.1)]">
                  <span className="material-symbols-outlined text-3xl" data-icon="auto_awesome">auto_awesome</span>
                </div>
                <h3 className="text-xl font-headline font-bold text-white mb-4 tracking-tight group-hover:text-primary transition-colors">Learning Paths</h3>
                <p className="text-on-surface-variant leading-relaxed text-[0.95rem] font-medium opacity-90">An adaptive pedagogical engine that evolves with every interaction, creating a singular study trajectory tailored to individual cognitive fingerprints.</p>
              </div>
            </div>
          </div>
        </section>

        {/* Visual Highlight Section */}
        <section className="snap-section min-h-screen flex items-center py-12 px-6">
          <div className="max-w-5xl mx-auto glass-panel p-2 rounded-[2.5rem] w-full">
            <div className="relative w-full aspect-[21/9] rounded-[2rem] overflow-hidden">
              <img className="w-full h-full object-cover opacity-60 mix-blend-luminosity hover:mix-blend-normal transition-all duration-1000" alt="Resonance Engine visualization" src="https://lh3.googleusercontent.com/aida-public/AB6AXuAaM5A0nx1hJ000BAk0U6X4AGL8OC1RbljExwFzz53JcZ4LZ6ALWlMGGdCaJtkPURZl1RlJnGgN30cbdVALr3lgYfxcjtM-pbckj7ekmjZjybGPjZ0pP4qCOfWg0GqQh42pGQ-vuuDzOKv2hh3u23bO323IRQw7rTXwF16LPhzWv7VhA0-HHNwkSyk9KSTR5q0Rz69gHFNs1YrJDw1uqpR4jC60389aJNgBKYlx5cFdvofX4w5ay-VT_Px2i5zyP_ijGnsn1yIFPf1-" />
              <div className="absolute inset-0 bg-gradient-to-t from-surface via-transparent to-transparent"></div>
              <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-12">
                <h2 className="text-3xl md:text-4xl font-headline font-light italic text-white mb-6 leading-tight">
                  &quot;The engine doesn&apos;t just teach;<br /> it <span className="text-primary font-bold">resonates</span>.&quot;
                </h2>
                <div className="flex items-center gap-4">
                  <div className="w-12 h-[1px] bg-primary/40"></div>
                  <span className="text-primary text-xs tracking-widest font-bold uppercase">Dr. Aris Thorne, Digital Provost</span>
                  <div className="w-12 h-[1px] bg-primary/40"></div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Footer */}
        <footer className="snap-section min-h-[60vh] flex flex-col justify-end bg-surface py-20 border-t border-white/5 relative z-10">
          <div className="max-w-7xl mx-auto px-6 w-full">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-12 mb-16">
              <div className="lg:col-span-2">
                <div className="flex items-center gap-2 mb-6">
                  <span className="material-symbols-outlined text-primary text-2xl" data-icon="blur_on">blur_on</span>
                  <span className="text-xl font-black text-white font-headline uppercase tracking-tighter">RESONANCE ENGINE</span>
                </div>
                <p className="text-on-surface-variant max-w-sm font-light leading-relaxed">
                  Defining the next epoch of intelligence mapping. We build the architecture for collective human progress.
                </p>
              </div>
              <div>
                <h4 className="text-white font-bold mb-6 text-sm uppercase tracking-widest">Navigation</h4>
                <ul className="space-y-4">
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Archives</Link></li>
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Research</Link></li>
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Engine Specs</Link></li>
                </ul>
              </div>
              <div>
                <h4 className="text-white font-bold mb-6 text-sm uppercase tracking-widest">Connect</h4>
                <ul className="space-y-4">
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Intelligence Hub</Link></li>
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Privacy Protocol</Link></li>
                  <li><Link className="text-on-surface-variant hover:text-primary transition-colors text-sm" href="#">Contact Unit</Link></li>
                </ul>
              </div>
            </div>
            <div className="pt-8 border-t border-white/5 flex flex-col md:flex-row justify-between items-center gap-6">
              <p className="text-xs uppercase tracking-[0.3em] text-on-surface-variant/50">© 2075 Resonance Engine. Distributed via Neuralink.</p>
              <div className="flex gap-6">
                <div className="w-8 h-8 rounded-full glass-panel flex items-center justify-center hover:bg-primary/20 transition-colors cursor-pointer">
                  <span className="material-symbols-outlined text-sm" data-icon="share">share</span>
                </div>
                <div className="w-8 h-8 rounded-full glass-panel flex items-center justify-center hover:bg-primary/20 transition-colors cursor-pointer">
                  <span className="material-symbols-outlined text-sm" data-icon="terminal">terminal</span>
                </div>
              </div>
            </div>
          </div>
        </footer>
      </main>
    </div>
  );
}

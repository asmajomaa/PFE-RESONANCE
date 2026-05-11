"use client";

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { supabase } from '../../lib/supabase';
import { useAuth } from '../context/AuthContext';

export default function FacultyLoginPage() {
  const router = useRouter();
  const { bypassAuth } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [isSignup, setIsSignup] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');

  useEffect(() => {
    // Parallax logic for immersive background
    const bg = document.querySelector('.bg-3d-network') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.005;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.005;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px) scale(1.05)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setSuccessMessage('');

    try {
      console.log('Starting faculty auth submission...', { isSignup, email });
      if (isSignup) {
        const { data, error: authError } = await supabase.auth.signUp({
          email,
          password,
          options: {
            data: { role: 'teacher', full_name: fullName }
          }
        });
        console.log('Faculty Signup response:', { data, authError });
        if (authError) { 
          setError(authError.message); 
          console.error('Faculty Signup error:', authError);
          return; 
        }
        setSuccessMessage('Account created! Check your email to confirm, then log in.');
        setIsSignup(false);
      } else {
        const trimmedEmail = email.trim();
        console.log('Attempting sign-in with:', { email: trimmedEmail, passwordLength: password.length });

        // DEMO FALLBACK: Pre-approved credentials
        if (trimmedEmail === 'teacher@resonance.dev' && password === 'teacher123') {
          console.log('Demo teacher credentials detected, bypassing Supabase...');
          await bypassAuth('teacher');
          router.push('/teacher');
          return;
        }

        const { data, error: authError } = await supabase.auth.signInWithPassword({
          email: trimmedEmail,
          password,
        });
        console.log('Faculty Signin response:', { data, authError });
        if (authError) { 
          setError(authError.message); 
          console.error('Faculty Signin error:', authError);
          return; 
        }
        if (data.session) { 
          console.log('Faculty session established, redirecting...');
          router.push('/teacher'); 
        } else {
          console.warn('Faculty login successful but no session returned. Is email confirmation required?');
          setError('Verification required. Please check your email.');
        }
      }
    } catch (err) {
      console.error('Unexpected faculty auth failure:', err);
      setError('Connection failed. Check your network.');
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSignIn = async () => {
    console.log('Mocking Google Sign-in for prototype...');
    bypassAuth('teacher');
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-y-auto flex flex-col relative items-center">
      {/* Background Layer: Immersive 3D Network */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      {/* Header: Consistent with Hero/Landing Page */}
      <header className="w-full p-6 md:px-12 flex justify-between items-center z-50 shrink-0 backdrop-blur-md bg-surface/10 border-b border-white/5">
        <div className="flex items-center gap-2.5">
          <Link href="/" className="flex items-center gap-4 cursor-pointer">
            <img 
              alt="Resonance Logo" 
              className="h-12 w-auto object-contain" 
              src="https://lh3.googleusercontent.com/aida/ADBb0ujPO1xV8U8fNtkLCpldjB6htjAn_tM2mVqsSxZdMWzkwI_P4wE-14VP7l6E0JPaAzYWcNjFIgbkMwqvk9fQBxQzHIrpmRNJM6uPQwO4v1_Ls-E0LQ_Od1NRkRHZBx3sASjVh5MMXigci0QkHWTMMM9HJ1K0mrPVTyk_1uP78WdEl7UehFR5F0azbFhHCz_aIMR5Xoo78uRQEEJB766HiXMRrfurVjlNpM-FjEir_wTzFikUokCpjBMnpSCaOtXZWjPemryrtJXkOQ" 
            />
            <span className="font-headline font-extrabold text-lg tracking-tight text-white">
              Resonance <span className="text-primary text-glow-primary">Engine</span>
            </span>
          </Link>
        </div>
        <div className="hidden md:flex gap-10 items-center">
          <nav className="flex gap-8 items-center">
            <span className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/60 cursor-default">Documentation</span>
            <span className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/60 cursor-default">Network Support</span>
            <div className="h-4 w-[1px] bg-white/10 mx-2"></div>
            <button className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-[10px] font-bold uppercase tracking-widest text-white hover:bg-white/10 transition-all">
              System Status
            </button>
          </nav>
        </div>
      </header>

      {/* Login Main Canvas: Centered & Non-Scrolling */}
      <main className="flex-1 w-full max-w-xl px-6 flex flex-col justify-center items-center pb-12">
        <div className="glass-card rounded-2xl p-8 md:p-12 w-full relative overflow-hidden group">
          {/* Hotspot decoration */}
          <div className="absolute -top-24 -right-24 w-64 h-64 bg-primary/10 rounded-full blur-[80px] pointer-events-none"></div>
          
          {/* Heading */}
          <div className="mb-10 text-center">
            <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-white/5 border border-white/10 text-primary text-[10px] font-bold uppercase tracking-[0.2em] mb-4">
              <span className="material-symbols-outlined text-sm" style={{ fontVariationSettings: "'FILL' 1" }}>verified_user</span>
              {isSignup ? 'Faculty Registration Protocol' : 'Faculty Authentication Protocol'}
            </div>
            <h1 className="text-4xl md:text-5xl font-headline font-extralight tracking-tighter text-white leading-none mb-3">
              {isSignup ? (<>Create Faculty <br /><span className="font-extrabold text-glow-primary text-primary">Account</span></>) : (<>Access Faculty <br /><span className="font-extrabold text-glow-primary text-primary">Command</span></>)}
            </h1>
            <p className="text-on-surface-variant font-body text-sm max-w-xs mx-auto leading-relaxed opacity-80">
              {isSignup ? 'Register to gain access to the Digital Observatory and classroom administration tools.' : 'Initialize your resonance session to access administrative tools and scholar analytics.'}
            </p>
          </div>

          {/* Success Message */}
          {successMessage && (
            <div className="mb-6 p-3 rounded-xl bg-primary/10 border border-primary/20 text-primary text-xs font-bold text-center">
              {successMessage}
            </div>
          )}

          {/* Error Message */}
          {error && (
            <div className="mb-6 p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-xs font-bold text-center">
              {error}
            </div>
          )}

          {/* Login Form */}
          <form className="space-y-6" onSubmit={handleSubmit}>
            <div className="space-y-5">
              {/* Institutional Email */}
              <div className="group relative">
                <label className="block text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/40 group-focus-within:text-primary mb-2 transition-colors">
                  Institutional Identifier
                </label>
                <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                  <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3">alternate_email</span>
                  <input 
                    className="w-full bg-transparent border-none py-2.5 px-0 text-on-surface font-body placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" 
                    placeholder="faculty@resonance.edu" 
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
              </div>
              {/* Full Name (signup only) */}
              {isSignup && (
                <div className="group relative">
                  <label className="block text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/40 group-focus-within:text-primary mb-2 transition-colors">
                    Full Name
                  </label>
                  <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                    <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3">person</span>
                    <input 
                      className="w-full bg-transparent border-none py-2.5 px-0 text-on-surface font-body placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" 
                      placeholder="Dr. Jane Smith" 
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                    />
                  </div>
                </div>
              )}
              {/* Password */}
              <div className="group relative">
                <label className="block text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/40 group-focus-within:text-primary mb-2 transition-colors">
                  Access Key
                </label>
                <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                  <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3">lock_open</span>
                  <input 
                    className="w-full bg-transparent border-none py-2.5 px-0 text-on-surface font-body placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" 
                    placeholder="••••••••••••" 
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={6}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-0 top-1/2 -translate-y-1/2 p-2 text-on-surface/30 hover:text-primary transition-colors"
                  >
                    <span className="material-symbols-outlined text-lg">
                      {showPassword ? 'visibility_off' : 'visibility'}
                    </span>
                  </button>
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between text-[10px] font-bold tracking-wider">
              <label className="flex items-center gap-2.5 cursor-pointer text-on-surface/60 hover:text-white transition-colors">
                <input className="w-3.5 h-3.5 rounded-sm bg-white/5 border-white/10 text-primary focus:ring-primary focus:ring-offset-surface transition-all" type="checkbox" />
                PERSIST SESSION
              </label>
              <span className="text-secondary/80 cursor-default uppercase tracking-wider underline underline-offset-4 decoration-secondary/20">AUTHENTICATION ISSUES?</span>
            </div>

            {/* Primary CTA */}
            <div className="pt-2 space-y-3">
              <button 
                type="submit"
                disabled={loading}
                className="group relative w-full overflow-hidden rounded-xl bg-primary px-8 py-4 transition-all hover:scale-[1.01] active:scale-[0.98] neon-primary-glow disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <div className="absolute inset-0 bg-gradient-to-r from-primary via-primary-dim to-primary opacity-0 group-hover:opacity-100 transition-opacity duration-500"></div>
                <span className="relative flex items-center justify-center gap-3 text-on-primary font-black uppercase tracking-[0.2em] text-xs">
                  {loading ? 'Processing...' : isSignup ? 'Create Account' : 'Initialize Dashboard'}
                  <span className="material-symbols-outlined text-lg">bolt</span>
                </span>
              </button>
              {/* SSO Alternative */}
              <button 
                type="button"
                onClick={handleGoogleSignIn}
                className="w-full py-4 bg-white/5 hover:bg-white/10 border border-white/10 rounded-2xl flex items-center justify-center gap-3 transition-all duration-300 group"
              >
                <img src="https://www.gstatic.com/images/branding/product/1x/gsa_512dp.png" className="w-5 h-5 group-hover:scale-110 transition-transform" />
                <span className="text-xs font-black uppercase tracking-[0.2em] text-white/70 group-hover:text-white transition-colors">Sign in with Google</span>
              </button>
            </div>
          </form>

          {/* Toggle Login/Signup */}
          <div className="mt-6 text-center">
            <button 
              type="button"
              onClick={() => { setIsSignup(!isSignup); setError(''); setSuccessMessage(''); }}
              className="text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/50 hover:text-primary transition-all"
            >
              {isSignup ? 'Already have an account? Sign In' : 'New faculty? Create Account'}
            </button>

            {/* DEBUG: Bypass Confirmation Button */}
            <button 
              type="button"
              onClick={() => bypassAuth('teacher')}
              className="mt-2 text-[10px] font-bold uppercase tracking-[0.2em] px-3 py-1 rounded bg-primary/10 text-primary border border-primary/20 hover:bg-primary/20 transition-all block mx-auto animate-pulse"
            >
              DEBUG: Bypass Confirmation
            </button>
          </div>

          {/* Bottom Link */}
          <div className="mt-4 text-center">
            <Link className="inline-flex items-center gap-2 text-[9px] font-bold uppercase tracking-[0.2em] text-on-surface/40 hover:text-secondary transition-all group" href="/login-student">
              Looking for Student Portal? <span className="text-secondary border-b border-secondary/20 group-hover:border-secondary transition-all">Click here</span>
              <span className="material-symbols-outlined text-sm">open_in_new</span>
            </Link>
          </div>
        </div>

        {/* System Status Metadata */}
        <div className="mt-8 flex justify-between items-center w-full px-4">
          <div className="flex gap-6">
            <div className="flex items-center gap-2">
              <div className="w-1 h-1 rounded-full bg-primary animate-pulse"></div>
              <span className="text-[8px] font-bold uppercase tracking-[0.3em] text-on-surface/30">ENGINE STABLE</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-1 h-1 rounded-full bg-secondary/40"></div>
              <span className="text-[8px] font-bold uppercase tracking-[0.3em] text-on-surface/30">v4.0.2</span>
            </div>
          </div>
          <div className="text-[8px] font-bold uppercase tracking-[0.3em] text-on-surface/20">
            Resonance Architecture © 2075
          </div>
        </div>
      </main>
    </div>
  );
}

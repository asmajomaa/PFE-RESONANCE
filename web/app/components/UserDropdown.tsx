"use client";

import React, { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { useAuth } from "../context/AuthContext";

export default function UserDropdown() {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const { user, logout } = useAuth();

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const displayName = user?.full_name || user?.username || "Guest Researcher";
  const userRole = user?.role === 'teacher' ? 'Faculty Lead' : 'Lead Scholar';

  return (
    <div className="relative" ref={dropdownRef}>
      <button 
        onClick={() => setIsOpen(!isOpen)}
        className="w-10 h-10 rounded-full border border-white/10 flex items-center justify-center bg-white/5 hover:bg-white/10 transition-all group overflow-hidden"
      >
        <span className="material-symbols-outlined text-white/70 group-hover:text-primary transition-colors text-2xl">account_circle</span>
      </button>

      {isOpen && (
        <div className="absolute right-0 mt-4 w-64 glass-panel rounded-2xl border border-white/10 py-3 shadow-[0_20px_50px_rgba(0,0,0,0.5)] z-[100] animate-in fade-in zoom-in duration-200">
          <div className="px-6 py-4 border-b border-white/5 mb-2">
            <p className="text-[10px] font-black text-primary uppercase tracking-[0.2em] mb-1">Authenticated Session</p>
            <p className="text-sm font-bold text-white truncate capitalize">{displayName}</p>
          </div>
          
          <div className="px-2 space-y-1">
            <Link 
              href="/access" 
              onClick={() => setIsOpen(false)}
              className="flex items-center gap-3 px-4 py-3 text-on-surface/70 hover:text-white hover:bg-white/5 rounded-xl transition-all group"
            >
              <span className="material-symbols-outlined text-xl group-hover:text-primary transition-colors">switch_account</span>
              <span className="text-[11px] font-bold uppercase tracking-widest">Switch Account</span>
            </Link>
            
            <button 
              onClick={() => {
                setIsOpen(false);
                logout();
              }}
              className="w-full flex items-center gap-3 px-4 py-3 text-on-surface/70 hover:text-white hover:bg-white/5 rounded-xl transition-all group"
            >
              <span className="material-symbols-outlined text-xl group-hover:text-red-400 transition-colors">logout</span>
              <span className="text-[11px] font-bold uppercase tracking-widest">Log Out</span>
            </button>
          </div>
          
          <div className="mt-4 px-6 pt-4 border-t border-white/5 flex gap-4">
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse"></div>
              <span className="text-[8px] font-black text-white/30 uppercase tracking-[0.1em]">{userRole}</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-1.5 h-1.5 rounded-full bg-secondary/40"></div>
              <span className="text-[8px] font-black text-white/30 uppercase tracking-[0.1em]">Verified</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

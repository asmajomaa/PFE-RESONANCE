import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom'; // ← replaces useRouter
import { useAuth } from '@/context/AuthContext';

export default function UserDropdown() {
  const { user, logout } = useAuth();
  const navigate = useNavigate(); // ← replaces useRouter()
  const [isOpen, setIsOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setIsOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const initials = user?.full_name
    ? user.full_name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2)
    : user?.email?.slice(0, 2).toUpperCase() ?? 'RE';

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-3 px-3 py-2 rounded-2xl hover:bg-white/5 border border-transparent hover:border-white/10 transition-all"
      >
        <div className="w-9 h-9 rounded-xl bg-primary/10 border border-primary/20 flex items-center justify-center text-primary font-black text-sm">
          {initials}
        </div>
        {user && (
          <div className="hidden md:flex flex-col items-start">
            <span className="text-[11px] font-bold text-white/80 leading-none">{user.full_name || user.username}</span>
            <span className="text-[9px] font-black uppercase tracking-widest text-primary/60">{user.role}</span>
          </div>
        )}
        <span className="material-symbols-outlined text-white/20 text-base">expand_more</span>
      </button>

      {isOpen && (
        <div className="absolute right-0 top-full mt-2 w-56 glass-panel border-white/10 rounded-2xl overflow-hidden z-50 shadow-2xl animate-in fade-in slide-in-from-top-2 duration-200">
          <div className="p-4 border-b border-white/5">
            <p className="text-xs font-bold text-white truncate">{user?.full_name || user?.username}</p>
            <p className="text-[10px] text-white/40 truncate">{user?.email}</p>
          </div>
          <div className="p-2 space-y-1">
            <button
              onClick={() => { navigate(user?.role === 'student' ? '/student' : '/teacher'); setIsOpen(false); }}
              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl hover:bg-white/5 text-white/60 hover:text-white transition-all text-left"
            >
              <span className="material-symbols-outlined text-sm">dashboard</span>
              <span className="text-[10px] font-black uppercase tracking-widest">Dashboard</span>
            </button>
            <div className="h-px bg-white/5 mx-2" />
            <button
              onClick={() => { logout(); setIsOpen(false); }}
              className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl hover:bg-red-500/10 text-red-400 hover:text-red-300 transition-all text-left"
            >
              <span className="material-symbols-outlined text-sm">logout</span>
              <span className="text-[10px] font-black uppercase tracking-widest">Sign Out</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

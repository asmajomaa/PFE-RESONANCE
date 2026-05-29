import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';

export default function StudentSidebar() {
  const location = useLocation();
  const pathname = location.pathname;
  const { user } = useAuth();

  const navItems = [
    {
      label: 'Current Resoroom',
      icon: 'biotech',
      href: '/student',
      active: pathname === '/student'
    },
    {
      label: 'Multiresoclass Connection',
      icon: 'hub',
      href: '/student/neural-map',
      active: pathname === '/student/neural-map'
    },
    {
      label: 'Resoclasses',
      icon: 'school',
      href: '/student/resoclasses',
      active: pathname === '/student/resoclasses' || pathname.startsWith('/student/resoclasses')
    },
    {
      label: 'Saved Connections',
      icon: 'inventory_2',
      href: '/student/neural-map#saved',
      active: false
    }
  ];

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
          {navItems.map((item) => (
            <Link 
              key={item.label}
              to={item.href}
              className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${
                item.active 
                ? 'text-primary bg-primary/10 border border-primary/20' 
                : 'text-on-surface/60 hover:text-white hover:bg-white/5'
              }`}
            >
              <span className="material-symbols-outlined text-[20px]">{item.icon}</span>
              <span className="text-xs font-bold uppercase tracking-widest">{item.label}</span>
            </Link>
          ))}
        </nav>

        {/* Sidebar Profile */}
        <div className="px-6 mt-auto pt-6">
          <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
            <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
              <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
            </div>
            <div className="flex flex-col min-w-0">
              <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Scholar'}</span>
              <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Research Candidate</span>
            </div>
            <span className="material-symbols-outlined text-white/20 text-sm ml-auto group-hover:text-primary transition-colors">settings</span>
          </div>
        </div>
      </div>
    </aside>
  );
}

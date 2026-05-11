'use client';

import React, { useState, useEffect } from 'react';
import ProtectedRoute from '../../components/Auth/ProtectedRoute';
import { useAuth } from '../../context/AuthContext';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import UserDropdown from '../../components/UserDropdown';

export default function ResoclassesPage() {
  const { user, token, logout } = useAuth();
  const pathname = usePathname();
  const [classes, setClasses] = useState([
    { id: '1', title: 'Advanced Quantum Mechanics', studentCount: 12, resonance: '84%', status: 'Active' },
    { id: '2', title: 'Intro to Neural Networks', studentCount: 45, resonance: '72%', status: 'Scheduled' }
  ]);

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div className="font-display bg-[#0a0c10] text-slate-100 h-screen overflow-hidden flex">
        {/* Sidebar (Synchronized with Dashboard) */}
        <aside className="w-72 flex flex-col border-r border-[#4cae54]/20 bg-[#11211d]/40 backdrop-blur-xl h-full z-20">
          <div className="p-6 border-b border-[#4cae54]/20">
            <div className="flex items-center gap-3">
              <div className="size-10 bg-[#4cae54] rounded-lg flex items-center justify-center text-white shadow-lg shadow-[#4cae54]/20">
                <span className="material-symbols-outlined">waves</span>
              </div>
              <div>
                <h1 className="text-lg font-bold leading-none">Resonance</h1>
                <p className="text-[#4cae54] text-[10px] font-black uppercase tracking-widest mt-1">Moderator v1.0</p>
              </div>
            </div>
          </div>

          <nav className="flex-1 overflow-y-auto p-4 space-y-6">
            <div className="space-y-1">
              <Link href="/teacher" className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${pathname === '/teacher' ? 'bg-[#4cae54] text-white shadow-lg shadow-[#4cae54]/10' : 'text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54]'}`}>
                <span className="material-symbols-outlined">dashboard</span>
                <span className="text-sm font-semibold">Command Center</span>
              </Link>
              <Link href="/teacher/resoclasses" className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${pathname === '/teacher/resoclasses' ? 'bg-[#4cae54] text-white shadow-lg shadow-[#4cae54]/10' : 'text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54]'}`}>
                <span className="material-symbols-outlined">school</span>
                <span className="text-sm font-semibold">My Resoclasses</span>
              </Link>
              <Link href="/teacher/upload" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">upload_file</span>
                <span className="text-sm font-semibold">Upload Materials</span>
              </Link>
              <Link href="/teacher/new-resoclass" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">add_circle</span>
                <span className="text-sm font-semibold">New Resoclass</span>
              </Link>
              <Link href="/teacher/statistics" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">monitoring</span>
                <span className="text-sm font-semibold">Class Statistics</span>
              </Link>
              <Link href="/teacher/neural-map" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">hub</span>
                <span className="text-sm font-semibold">Neural Maps</span>
              </Link>
            </div>
          </nav>

          <div className="mt-auto p-8">
            <button onClick={logout} className="w-full py-3.5 bg-red-600/10 hover:bg-red-600/20 text-red-500 text-[10px] font-black rounded-xl transition-all flex items-center justify-center gap-2 uppercase tracking-widest border border-red-500/10">
              <span className="material-symbols-outlined text-sm">logout</span>
              Logout
            </button>
          </div>
        </aside>

        <main className="flex-1 flex flex-col relative overflow-hidden bg-[#090e0c]">
          <header className="h-16 flex items-center justify-between px-8 bg-[#11211d]/60 backdrop-blur-md border-b border-[#4cae54]/20 z-10 shrink-0">
            <div className="flex items-center gap-6">
              <h2 className="text-xs font-black tracking-[0.2em] text-white uppercase">My Resoclasses</h2>
            </div>
            <UserDropdown />
          </header>

          <div className="flex-1 p-8 overflow-y-auto">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {classes.map((cls) => (
                <div key={cls.id} className="group relative bg-[#11211d]/40 backdrop-blur-xl border border-[#4cae54]/20 rounded-3xl p-6 hover:border-[#4cae54]/50 transition-all duration-500 shadow-2xl">
                  <div className="flex items-start justify-between mb-6">
                    <div className="size-12 bg-[#4cae54]/10 rounded-2xl flex items-center justify-center text-[#4cae54] group-hover:scale-110 transition-transform">
                      <span className="material-symbols-outlined text-3xl">school</span>
                    </div>
                    <span className={`px-3 py-1 rounded-full text-[10px] font-black uppercase tracking-widest ${cls.status === 'Active' ? 'bg-[#4cae54]/20 text-[#4cae54]' : 'bg-orange-500/20 text-orange-400'}`}>
                      {cls.status}
                    </span>
                  </div>
                  
                  <h3 className="text-xl font-bold text-white mb-2 group-hover:text-[#4cae54] transition-colors">{cls.title}</h3>
                  <div className="space-y-4 mb-8">
                    <div className="flex items-center justify-between text-slate-400">
                      <span className="text-xs flex items-center gap-2">
                        <span className="material-symbols-outlined text-sm">groups</span>
                        Students
                      </span>
                      <span className="text-sm font-bold text-white">{cls.studentCount}</span>
                    </div>
                    <div className="flex items-center justify-between text-slate-400">
                      <span className="text-xs flex items-center gap-2">
                        <span className="material-symbols-outlined text-sm">analytics</span>
                        Avg Resonance
                      </span>
                      <span className="text-sm font-bold text-[#4cae54]">{cls.resonance}</span>
                    </div>
                  </div>

                  <div className="flex gap-3">
                    <Link href="/teacher" className="flex-1 py-3 bg-[#4cae54] hover:bg-[#4cae54]/80 text-white text-[10px] font-black uppercase tracking-widest rounded-xl transition-all flex items-center justify-center gap-2">
                      <span className="material-symbols-outlined text-sm">dashboard</span>
                      Enter
                    </Link>
                    <Link href="/teacher/neural-map" className="flex-1 py-3 bg-white/5 hover:bg-white/10 text-white text-[10px] font-black uppercase tracking-widest rounded-xl border border-white/10 transition-all flex items-center justify-center gap-2">
                      <span className="material-symbols-outlined text-sm">hub</span>
                      Map
                    </Link>
                  </div>
                </div>
              ))}

              {/* Add New Class Card */}
              <Link href="/teacher/new-resoclass" className="group flex flex-col items-center justify-center bg-transparent border-2 border-dashed border-[#4cae54]/20 rounded-3xl p-6 hover:bg-[#4cae54]/5 hover:border-[#4cae54]/50 transition-all group min-h-[300px]">
                <div className="size-16 bg-[#4cae54]/10 rounded-full flex items-center justify-center text-[#4cae54] mb-4 group-hover:rotate-90 transition-transform duration-500">
                  <span className="material-symbols-outlined text-4xl">add</span>
                </div>
                <p className="text-sm font-bold text-slate-400 group-hover:text-white transition-colors">Create New Resoclass</p>
                <p className="text-[10px] text-slate-500 mt-1 uppercase tracking-widest">Deploy a knowledge map</p>
              </Link>
            </div>
          </div>
        </main>
      </div>
    </ProtectedRoute>
  );
}

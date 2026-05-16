'use client';

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";
import { useAuth } from "../../context/AuthContext";

interface UploadProgress {
  [fileName: string]: {
    status: 'pending' | 'uploading' | 'success' | 'error';
    progress: number;
    error?: string;
  }
}

export default function NewResoroomPage() {
  const { token, user } = useAuth();
  const [resoroomName, setResoroomName] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadStatus, setUploadStatus] = useState<UploadProgress>({});
  const [overallMessage, setOverallMessage] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);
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

  const handleFiles = (newFiles: FileList | null) => {
    if (!newFiles) return;
    const filesArray = Array.from(newFiles);
    setFiles(prev => [...prev, ...filesArray]);
    
    const newStatus = { ...uploadStatus };
    filesArray.forEach(file => {
      newStatus[file.name] = { status: 'pending', progress: 0 };
    });
    setUploadStatus(newStatus);
    setOverallMessage('');
  };

  const onDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const onDragLeave = () => {
    setIsDragging(false);
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  const removeFile = (index: number) => {
    const fileName = files[index].name;
    setFiles(prev => prev.filter((_, i) => i !== index));
    const newStatus = { ...uploadStatus };
    delete newStatus[fileName];
    setUploadStatus(newStatus);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resoroomName || files.length === 0) return;
    
    setIsSubmitting(true);
    setOverallMessage('Initializing Neural Synthesis...');

    try {
      // 1. Create the room first
      const roomRes = await fetch(`${API_URL}/room/create`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: resoroomName,
          description: `Student Resoroom: ${resoroomName}`,
          teacher_id: user?.email || 'student-lead'
        })
      });
      
      if (!roomRes.ok) throw new Error('Failed to initialize resoroom container.');
      
      const responseData = await roomRes.json();
      const roomData = responseData.room;
      
      // 2. Upload files and capture Node IDs
      let successCount = 0;
      const fileMetadata = [];
      
      for (const file of files) {
        setUploadStatus(prev => ({
          ...prev,
          [file.name]: { ...prev[file.name], status: 'uploading', progress: 50 }
        }));

        const formData = new FormData();
        formData.append('file', file);
        formData.append('content_type', 'theory');

        try {
          const uploadRes = await fetch(`${API_URL}/upload?content_type=theory&room_id=${roomData.id}`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData
          });

          if (uploadRes.ok) {
            const uploadData = await uploadRes.json();
            setUploadStatus(prev => ({
              ...prev,
              [file.name]: { status: 'success', progress: 100 }
            }));
            
            fileMetadata.push({
              id: uploadData.node_id || uploadData.id,
              name: file.name,
              size: (file.size / 1024 / 1024).toFixed(1) + ' MB',
              type: file.name.split('.').pop()?.toUpperCase() || 'PDF'
            });
            successCount++;
          } else {
            throw new Error('Upload failed');
          }
        } catch (err) {
          setUploadStatus(prev => ({
            ...prev,
            [file.name]: { status: 'error', progress: 0, error: 'Synthesis failed' }
          }));
        }
      }

      // 3. Sync with LocalStorage for Dashboard visibility
      const savedRoomsRaw = localStorage.getItem('reso_rooms');
      const savedRooms = savedRoomsRaw ? JSON.parse(savedRoomsRaw) : [];
      const newRoom = {
        id: roomData.id,
        title: roomData.name,
        img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop",
        mastery: 0
      };
      localStorage.setItem('reso_rooms', JSON.stringify([...savedRooms, newRoom]));

      // 4. Save file metadata to LocalStorage for Room-specific persistence
      if (user?.id) {
        const assetsKey = `reso_assets_u${user.id}_r${roomData.id}`;
        localStorage.setItem(assetsKey, JSON.stringify(fileMetadata));
      }

      setOverallMessage(`Cluster established. ${successCount} nodes active. Redirecting...`);
      setTimeout(() => router.push('/student'), 2000);

    } catch (err: any) {
      setOverallMessage(`Synthesis interrupted: ${err.message}`);
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        <aside className="hidden md:flex flex-col w-72 bg-black/20 border-r border-white/5 relative z-20 backdrop-blur-xl sticky top-0 h-screen">
          <div className="flex flex-col h-full py-8">
            <Link href="/" className="flex items-center gap-4 px-8 mb-10 cursor-pointer group">
              <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
                <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
              </div>
              <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
            </Link>

            <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                <span className="material-symbols-outlined text-[20px]">biotech</span>
                <span className="text-xs font-bold uppercase tracking-widest">Current Resoroom</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Multiresoclass Connection</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>
            </nav>

            <div className="px-6 absolute bottom-0 left-0 w-full p-6">
              <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
                <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
                  <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
                </div>
                <div className="flex flex-col min-w-0">
                  <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Scholar'}</span>
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Research Lead</span>
                </div>
                <span className="material-symbols-outlined text-white/20 text-sm ml-auto group-hover:text-primary transition-colors">settings</span>
              </div>
            </div>
          </div>
        </aside>

        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative overflow-y-auto">
          <header className="sticky top-0 w-full z-50 header-glass">
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end">
              <div className="flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1000px] mx-auto">
              <Link href="/student" className="inline-flex items-center gap-2 text-white/40 hover:text-primary transition-colors uppercase tracking-[0.2em] text-[10px] font-black mb-12 group">
                <span className="material-symbols-outlined text-sm group-hover:-translate-x-1 transition-transform">arrow_back</span>
                Back to Observatory
              </Link>

              <div className="mb-16">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-4">
                  Initialize <span className="text-primary font-bold">Resoroom</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-2xl opacity-80">
                  Configure a new synthetic intelligence environment with multiple data streams.
                </p>
              </div>

              <form onSubmit={handleSubmit} className="glass-panel rounded-[2.5rem] p-1 border-white/10 shadow-3xl overflow-hidden bg-black/40">
                <div className="p-8 md:p-16 space-y-12">
                  <div className="space-y-4">
                    <label className="text-[11px] font-black text-primary uppercase tracking-[0.3em] block ml-1">name:</label>
                    <div className="relative group">
                      <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-white/30 group-focus-within:text-primary transition-colors">fingerprint</span>
                      <input 
                        className="w-full bg-white/5 rounded-2xl px-16 py-6 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-xl font-light text-white placeholder:text-white/10 backdrop-blur-md outline-none" 
                        placeholder="Cluster Identifier" 
                        type="text" 
                        value={resoroomName}
                        onChange={(e) => setResoroomName(e.target.value)}
                        required
                      />
                    </div>
                  </div>

                  <div className="space-y-4">
                    <label className="text-[11px] font-black text-primary uppercase tracking-[0.3em] block ml-1">Neural Ingestion Zone (Bulk Support)</label>
                    <div 
                      onDragOver={onDragOver}
                      onDragLeave={onDragLeave}
                      onDrop={onDrop}
                      onClick={() => fileInputRef.current?.click()}
                      className={`rounded-[2rem] p-16 flex flex-col items-center justify-center text-center cursor-pointer transition-all duration-500 group overflow-hidden relative border-2 border-dashed
                        ${isDragging ? 'border-primary bg-primary/10 scale-[1.02]' : 'border-white/10 bg-white/[0.02] hover:border-primary/40 hover:bg-primary/[0.03]'}`}
                    >
                      <input 
                        type="file" 
                        ref={fileInputRef} 
                        onChange={(e) => handleFiles(e.target.files)} 
                        className="hidden" 
                        multiple
                      />
                      <div className="relative z-10 flex flex-col items-center">
                        <div className="w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center mb-8 border border-primary/20 group-hover:scale-110 transition-transform duration-500 shadow-[0_0_30px_rgba(76,174,84,0.1)]">
                          <span className="material-symbols-outlined text-4xl text-primary animate-pulse">
                             cloud_upload
                          </span>
                        </div>
                        <h3 className="text-2xl font-headline font-medium text-white mb-4">
                          {files.length > 0 ? `${files.length} streams selected` : "Stream Data Into Observatory"}
                        </h3>
                        <p className="text-on-surface-variant max-w-sm mx-auto font-light">
                          Drag and drop multiple files or datasets here to begin cluster synthesis.
                        </p>
                      </div>
                    </div>
                  </div>

                  {files.length > 0 && (
                    <div className="space-y-4 max-h-60 overflow-y-auto pr-2 custom-scrollbar">
                      {files.map((file, idx) => (
                        <div key={idx} className="flex items-center gap-4 p-4 rounded-xl bg-white/5 border border-white/10">
                          <span className="material-symbols-outlined text-white/30">description</span>
                          <div className="flex-1 min-w-0">
                            <p className="text-xs font-bold text-white truncate">{file.name}</p>
                            <p className="text-[9px] text-white/40 uppercase tracking-widest">{(file.size / 1024).toFixed(1)} KB</p>
                          </div>
                          {uploadStatus[file.name]?.status === 'uploading' && <span className="material-symbols-outlined text-primary animate-spin">sync</span>}
                          {uploadStatus[file.name]?.status === 'success' && <span className="material-symbols-outlined text-primary">check_circle</span>}
                          <button type="button" onClick={(e) => { e.stopPropagation(); removeFile(idx); }} className="text-white/20 hover:text-red-400 transition-colors">
                            <span className="material-symbols-outlined text-sm">close</span>
                          </button>
                        </div>
                      ))}
                    </div>
                  )}

                  {overallMessage && (
                    <div className="p-4 rounded-xl bg-primary/10 border border-primary/20 text-primary text-center text-[10px] font-black uppercase tracking-widest">
                      {overallMessage}
                    </div>
                  )}

                  <button 
                    type="submit"
                    disabled={!resoroomName || files.length === 0 || isSubmitting}
                    className="w-full py-6 bg-primary hover:bg-primary-dim text-on-primary rounded-2xl font-black uppercase tracking-[0.4em] text-sm shadow-[0_10px_40px_-10px_rgba(76,174,84,0.5)] transition-all duration-300 hover:-translate-y-1 flex items-center justify-center gap-3 disabled:opacity-30"
                  >
                    <span className="material-symbols-outlined text-xl">{isSubmitting ? 'hourglass_empty' : 'rocket_launch'}</span>
                    {isSubmitting ? 'SYNTHESIZING...' : 'Establish Intelligence Cluster'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

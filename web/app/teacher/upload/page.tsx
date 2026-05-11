'use client';

import React, { useState } from 'react';
import ProtectedRoute from '../../components/Auth/ProtectedRoute';
import { useAuth } from '../../context/AuthContext';
import Link from 'next/link';
import UserDropdown from '../../components/UserDropdown';

export default function TeacherUpload() {
  const { token } = useAuth();
  const [file, setFile] = useState<File | null>(null);
  const [contentType, setContentType] = useState<'theory' | 'exercise' | 'code' | 'example'>('theory');
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState('');
  const [status, setStatus] = useState<'idle' | 'success' | 'error'>('idle');

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
      setStatus('idle');
      setMessage('');
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;

    setUploading(true);
    setMessage('Synchronizing with Resonance Engine...');

    const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await fetch(`${API_URL}/upload?content_type=${contentType}`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`
        },
        body: formData
      });

      if (response.ok) {
        setStatus('success');
        setMessage('Neural Mapping Complete. Knowledge node established.');
      } else {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Upload failed');
      }
    } catch (err: unknown) {
      setStatus('error');
      const errorMessage = err instanceof Error ? err.message : 'Unknown error occurred';
      setMessage(`Sync Failed: ${errorMessage}`);
    } finally {
      setUploading(false);
    }
  };

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div className="font-display bg-[#0a0c10] text-slate-100 min-h-screen flex flex-col items-center justify-center p-6 relative overflow-hidden">
        {/* Background blobs */}
        <div className="absolute inset-0 z-0 pointer-events-none overflow-hidden opacity-30">
          <div className="wave-blob w-[600px] h-[600px] bg-[#4cae54] top-[-10%] left-[-10%]"></div>
          <div className="wave-blob w-[500px] h-[500px] bg-[#2196f3] bottom-[-10%] right-[-10%]" style={{ animationDelay: '-5s' }}></div>
        </div>

        <Link href="/teacher" className="absolute top-10 left-10 flex items-center gap-2 text-slate-400 hover:text-[#4cae54] transition-all z-20 group">
          <span className="material-symbols-outlined group-hover:-translate-x-1 transition-transform">arrow_back</span>
          <span className="text-sm font-black uppercase tracking-widest">Command Center</span>
        </Link>

        <div className="absolute top-10 right-10 z-20">
          <UserDropdown />
        </div>

        <div className="w-full max-w-xl glass-panel rounded-[2.5rem] p-12 border-white/10 relative z-10 shadow-2xl">
          <div className="text-center mb-12">
            <div className="inline-flex items-center justify-center size-20 bg-gradient-to-br from-[#4cae54] to-[#2196f3] rounded-3xl mb-8 shadow-xl shadow-[#4cae54]/20 animate-resonance-sphere">
              <span className="material-symbols-outlined text-4xl text-white">cloud_upload</span>
            </div>
            <h1 className="text-4xl font-black mb-4 tracking-tighter">Knowledge Upload</h1>
            <p className="text-slate-400 font-medium">Inject new learning materials directly into the Resonance Neural Map.</p>
          </div>

          <form onSubmit={handleUpload} className="space-y-8">
            <div className="grid grid-cols-2 gap-4">
              {(['theory', 'exercise', 'code', 'example'] as const).map((type) => (
                <button
                  key={type}
                  type="button"
                  onClick={() => setContentType(type)}
                  className={`py-3 px-4 rounded-2xl text-[10px] font-black uppercase tracking-widest border transition-all
                    ${contentType === type 
                      ? 'bg-[#4cae54]/20 border-[#4cae54] text-[#4cae54]' 
                      : 'bg-white/5 border-white/10 text-slate-500 hover:border-white/20'}`}
                >
                  {type}
                </button>
              ))}
            </div>

            <div className="relative group">
              <input 
                type="file" 
                id="file-upload" 
                className="hidden" 
                onChange={handleFileChange}
                accept=".pdf,.txt,.md"
              />
              <label 
                htmlFor="file-upload"
                className={`flex flex-col items-center justify-center w-full h-48 border-2 border-dashed rounded-[2rem] cursor-pointer transition-all duration-500
                  ${status === 'success' ? 'border-[#4cae54] bg-[#4cae54]/10' : 
                    status === 'error' ? 'border-red-500/50 bg-red-500/5' : 
                    'border-white/10 bg-white/5 hover:bg-white/10 hover:border-[#4cae54]/50'}`}
              >
                <div className="flex flex-col items-center justify-center pt-5 pb-6 text-center px-4">
                  <span className={`material-symbols-outlined text-4xl mb-3 transition-colors
                    ${status === 'success' ? 'text-[#4cae54]' : 'text-slate-500 group-hover:text-[#4cae54]'}`}>
                    {status === 'success' ? 'check_circle' : 'file_upload'}
                  </span>
                  <p className="mb-1 text-[10px] font-black uppercase tracking-widest text-slate-300">
                    {file ? file.name : 'Select File'}
                  </p>
                </div>
              </label>
            </div>

            {uploading && (
                <div className="space-y-3">
                   <div className="flex justify-between text-[10px] font-black uppercase tracking-widest text-[#4cae54]">
                      <span>Synchronizing...</span>
                      <span>78%</span>
                   </div>
                   <div className="w-full h-2 bg-white/5 rounded-full overflow-hidden p-0.5 border border-white/10">
                      <div className="h-full bg-gradient-to-r from-[#4cae54] to-[#2196f3] rounded-full animate-pulse" style={{ width: '78%' }}></div>
                   </div>
                </div>
            )}

            {message && (
              <div className={`p-4 rounded-2xl text-center text-xs font-black uppercase tracking-widest border transition-all animate-in fade-in slide-in-from-bottom-2
                ${status === 'success' ? 'bg-[#4cae54]/10 border-[#4cae54]/20 text-[#4cae54]' : 
                  status === 'error' ? 'bg-red-500/10 border-red-500/20 text-red-500' : 
                  'bg-white/5 border-white/10 text-slate-400'}`}>
                {message}
              </div>
            )}

            <button 
              type="submit"
              disabled={!file || uploading}
              className={`w-full h-16 rounded-[1.25rem] font-black uppercase tracking-[0.2em] transition-all flex items-center justify-center gap-3 shadow-xl
                ${!file || uploading ? 'bg-slate-800 text-slate-600 cursor-not-allowed' : 'bg-[#4cae54] hover:bg-[#4cae54]/80 text-white shadow-[#4cae54]/20 active:scale-[0.98]'}`}
            >
              <span className="material-symbols-outlined font-bold">bolt</span>
              Establish Resonance
            </button>
          </form>
        </div>
      </div>
    </ProtectedRoute>
  );
}

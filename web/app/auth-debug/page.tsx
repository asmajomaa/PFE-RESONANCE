'use client';

import { useAuth } from '../context/AuthContext';
import { supabase } from '../../lib/supabase';
import { useState, useEffect } from 'react';

export default function AuthDebugPage() {
  const { user, token, isLoading } = useAuth();
  const [session, setSession] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data, error }) => {
      if (error) setError(error.message);
      setSession(data.session);
    });
  }, []);

  return (
    <div className="p-10 bg-slate-900 text-white min-h-screen font-mono">
      <h1 className="text-2xl font-bold mb-6 text-green-400">Auth Debug Portal</h1>
      
      <div className="space-y-6">
        <section className="p-4 bg-slate-800 rounded-lg border border-slate-700">
          <h2 className="text-sm uppercase tracking-widest text-slate-400 mb-2">Context State</h2>
          <div className="grid grid-cols-2 gap-2">
            <span>Loading:</span> <span className={isLoading ? "text-yellow-400" : "text-green-400"}>{String(isLoading)}</span>
            <span>User ID:</span> <span>{user?.id || 'null'}</span>
            <span>User Role:</span> <span>{user?.role || 'null'}</span>
            <span>Token:</span> <span className="truncate">{token ? 'Present' : 'null'}</span>
          </div>
        </section>

        <section className="p-4 bg-slate-800 rounded-lg border border-slate-700">
          <h2 className="text-sm uppercase tracking-widest text-slate-400 mb-2">Supabase Session</h2>
          <pre className="text-[10px] overflow-auto max-h-40 bg-black p-2 rounded">
            {JSON.stringify(session, null, 2) || 'No active session'}
          </pre>
        </section>

        <section className="p-4 bg-slate-800 rounded-lg border border-slate-700">
          <h2 className="text-sm uppercase tracking-widest text-slate-400 mb-2">Metadata</h2>
          <div className="text-[10px]">
            <p>Supabase URL: {process.env.NEXT_PUBLIC_SUPABASE_URL}</p>
            <p>Using Placeholder: {String(process.env.NEXT_PUBLIC_SUPABASE_URL?.includes('placeholder'))}</p>
          </div>
        </section>

        {error && (
          <section className="p-4 bg-red-900/50 rounded-lg border border-red-700">
            <h2 className="text-sm uppercase tracking-widest text-red-400 mb-2">Errors</h2>
            <p className="text-red-300">{error}</p>
          </section>
        )}

        <div className="flex gap-4">
          <button 
            onClick={() => window.location.href = '/login-student'}
            className="px-4 py-2 bg-blue-600 rounded text-sm hover:bg-blue-500"
          >
            Go to Login
          </button>
          <button 
            onClick={() => supabase.auth.signOut()}
            className="px-4 py-2 bg-red-600 rounded text-sm hover:bg-red-500"
          >
            Clear Session (Sign Out)
          </button>
        </div>
      </div>
    </div>
  );
}

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { supabase } from '@/lib/supabase';
import { User as SupabaseUser } from '@supabase/supabase-js';

interface User {
  id: string;
  username: string;
  email: string | null;
  full_name: string | null;
  role: 'student' | 'teacher';
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string) => Promise<void>;
  logout: () => void;
  isLoading: boolean;
  bypassAuth: (role: 'student' | 'teacher') => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const navigate = useNavigate(); // ← replaces useRouter()

  const fetchProfile = async (supabaseUser: SupabaseUser, sessionToken: string) => {
    try {
      const { data: profile, error } = await supabase
        .from('profiles')
        .select('*')
        .eq('id', supabaseUser.id)
        .single();

      if (error) {
        console.error('Error fetching profile:', error);
        // Profile missing — create it on-the-fly using metadata, defaulting to 'student'
        // Never trust client-supplied role for the fallback path
        setUser({
          id: supabaseUser.id,
          username: supabaseUser.email || '',
          email: supabaseUser.email || '',
          full_name: supabaseUser.user_metadata?.full_name || null,
          role: 'student',
        });
      } else {
        setUser({
          id: profile.id,
          username: profile.email,
          email: profile.email,
          full_name: profile.full_name,
          role: profile.role as 'student' | 'teacher',
        });
      }
      setToken(sessionToken);
    } catch (error) {
      console.error('Failed to process auth state:', error);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (session) {
        fetchProfile(session.user, session.access_token);
      } else {
        setIsLoading(false);
      }
    });

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) {
        fetchProfile(session.user, session.access_token);
      } else {
        setUser(null);
        setToken(null);
        setIsLoading(false);
      }
    });

    return () => subscription.unsubscribe();
  }, []);

  const login = async (newToken: string) => { setToken(newToken); };

  const bypassAuth = (role: 'student' | 'teacher') => {
    setUser({
      id: `dev-${role}-id`,
      username: `dev_${role}`,
      email: `dev@resonance.local`,
      full_name: role === 'teacher' ? 'Dev Teacher' : 'Dev Student',
      role,
    });
    setToken(import.meta.env.VITE_DEV_BYPASS_TOKEN || 'dev-bypass');
    setIsLoading(false);
    navigate(role === 'student' ? '/student' : '/teacher');
  };

  const logout = async () => {
    await supabase.auth.signOut();
    setUser(null);
    setToken(null);
    navigate('/login'); // ← replaces router.push
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout, isLoading, bypassAuth }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) throw new Error('useAuth must be used within an AuthProvider');
  return context;
}

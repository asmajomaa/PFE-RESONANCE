'use client';

import { useAuth } from '../../context/AuthContext';
import { useRouter, usePathname } from 'next/navigation';
import { useEffect } from 'react';

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowedRoles?: ('student' | 'teacher')[];
}

export default function ProtectedRoute({ children, allowedRoles }: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  const allowedRolesString = JSON.stringify(allowedRoles);

  useEffect(() => {
    if (!isLoading) {
      if (!user) {
        if (pathname !== '/login') {
          router.push(`/login?redirect=${pathname}`);
        }
      } else if (allowedRoles && !allowedRoles.includes(user.role)) {
        const target = user.role === 'student' ? '/student' : '/teacher';
        if (pathname !== target) {
          router.push(target);
        }
      }
    }
  }, [user, isLoading, router, pathname, allowedRolesString]);

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0a0a0a] text-[#00ff9d]">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-[#00ff9d]"></div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return null;
  }

  return <>{children}</>;
}

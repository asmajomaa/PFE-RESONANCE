import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import './lib/installAuthFetch'; // side effect: attach Supabase bearer token to backend fetches
import App from './App';
import ErrorBoundary from '@/components/ErrorBoundary';
import './index.css';

// NOTE: React.StrictMode is intentionally NOT used here. In dev it double-mounts
// every component, and react-force-graph-3d cannot survive that — its animation
// loop (tickFrame → layoutTick) keeps running against a torn-down layout from the
// discarded first mount and throws "Cannot read properties of undefined (reading
// 'tick')", which leaves the 3D graph blank. StrictMode is a dev-only aid and has
// no effect on production behaviour, so dropping it costs nothing here.
ReactDOM.createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <AuthProvider>
      <ErrorBoundary scope="app">
        <App />
      </ErrorBoundary>
    </AuthProvider>
  </BrowserRouter>
);

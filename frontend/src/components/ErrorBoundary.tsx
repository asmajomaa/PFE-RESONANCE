import React from 'react';

interface Props {
  children: React.ReactNode;
  /** Optional label shown in the fallback so we know which boundary tripped. */
  scope?: string;
  /** Optional custom fallback renderer. */
  fallback?: (error: Error, reset: () => void) => React.ReactNode;
}

interface State {
  error: Error | null;
}

/**
 * Catches render/effect exceptions so a single broken subtree (e.g. the WebGL
 * force-graph) shows a recoverable message instead of unmounting the whole app
 * and leaving a blank black screen.
 */
export default class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error(`[ErrorBoundary${this.props.scope ? `:${this.props.scope}` : ''}]`, error, info);
  }

  reset = () => this.setState({ error: null });

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;

    if (this.props.fallback) return this.props.fallback(error, this.reset);

    return (
      <div className="flex flex-col items-center justify-center min-h-[300px] w-full p-10 text-center">
        <div className="w-16 h-16 rounded-2xl bg-red-500/10 border border-red-500/30 flex items-center justify-center mb-5">
          <span className="material-symbols-outlined text-3xl text-red-400">error</span>
        </div>
        <h3 className="text-lg font-bold text-white mb-2 uppercase tracking-widest">
          Something broke{this.props.scope ? ` in ${this.props.scope}` : ''}
        </h3>
        <p className="text-white/50 text-xs max-w-md mb-4 font-mono break-words">
          {error.message || String(error)}
        </p>
        <button
          onClick={this.reset}
          className="px-6 py-3 bg-white/5 border border-white/10 rounded-xl text-[10px] font-black uppercase tracking-widest text-white/70 hover:text-white hover:bg-white/10 transition-all"
        >
          Try again
        </button>
      </div>
    );
  }
}

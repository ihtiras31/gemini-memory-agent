import { BrainCircuit, History, KeyRound, Loader2, MessageSquare, Plus, Trash2 } from 'lucide-react';
import type { HealthStatus, Session } from '../types';

interface Props {
  sessions: Session[];
  activeSessionId: string | null;
  health: HealthStatus | null;
  syncing: boolean;
  onSelectSession: (id: string) => void;
  onCreateSession: () => void;
  onDeleteSession: (id: string) => void;
  onOpenSettings: () => void;
  onSyncAntigravity: () => void;
}

export function SessionSidebar({
  sessions,
  activeSessionId,
  health,
  syncing,
  onSelectSession,
  onCreateSession,
  onDeleteSession,
  onOpenSettings,
  onSyncAntigravity,
}: Props) {
  const isLive = health?.mode === 'live';

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-slate-800/80 bg-[#0F1523]">
      {/* Brand */}
      <div className="border-b border-slate-800/80 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500/20 to-violet-500/20 ring-1 ring-cyan-400/30">
              <BrainCircuit className="h-5 w-5 text-cyan-400" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-slate-100">Mnemo</h1>
              <p className="text-[11px] text-slate-400">Gemini Hafıza Ajanı</p>
            </div>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium ring-1 ${
              isLive
                ? 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/30'
                : 'bg-amber-500/10 text-amber-300 ring-amber-500/30'
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${isLive ? 'bg-emerald-400' : 'bg-amber-400'}`} />
            {isLive ? 'Live Gemini' : 'Demo Modu'}
          </span>
        </div>

        <button
          onClick={onCreateSession}
          className="mt-3.5 flex w-full items-center justify-center gap-2 rounded-xl bg-cyan-500 px-3 py-2 text-xs font-semibold text-slate-950 shadow-sm shadow-cyan-500/20 transition hover:bg-cyan-400 cursor-pointer"
        >
          <Plus className="h-4 w-4" />
          Yeni Sohbet
        </button>
      </div>

      {/* Session List */}
      <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
        <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
          Sohbet Oturumları ({sessions.length})
        </div>
        {sessions.map((s) => {
          const active = s.id === activeSessionId;
          return (
            <div
              key={s.id}
              onClick={() => onSelectSession(s.id)}
              className={`group flex cursor-pointer items-start justify-between gap-2 rounded-xl px-3 py-2.5 transition ${
                active
                  ? 'bg-slate-800/90 text-slate-100 ring-1 ring-cyan-500/30'
                  : 'text-slate-300 hover:bg-slate-800/40'
              }`}
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <MessageSquare className={`h-3.5 w-3.5 shrink-0 ${active ? 'text-cyan-400' : 'text-slate-500'}`} />
                  <span className="truncate text-xs font-medium">{s.title || 'Yeni Sohbet'}</span>
                </div>
                {s.summary ? (
                  <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-slate-400">
                    {s.summary}
                  </p>
                ) : (
                  <p className="mt-1 text-[11px] italic text-slate-500">Henüz mesaj yok</p>
                )}
              </div>
              <button
                type="button"
                title="Sohbeti sil"
                onClick={(e) => {
                  e.stopPropagation();
                  onDeleteSession(s.id);
                }}
                className="rounded-lg p-1 text-slate-500 opacity-0 transition hover:bg-rose-500/15 hover:text-rose-400 group-hover:opacity-100 cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          );
        })}
      </div>

      {/* Footer / Settings */}
      <div className="border-t border-slate-800/80 p-3 space-y-2">
        <div className="flex items-center justify-between px-1 text-[11px] text-slate-400">
          <span>Aktif Anı:</span>
          <span className="font-mono font-semibold text-cyan-300">{health?.active_memories ?? 0}</span>
        </div>
        <button
          type="button"
          onClick={onSyncAntigravity}
          disabled={syncing}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-900/60 px-3 py-2 text-xs font-medium text-violet-300 transition hover:border-violet-500/40 hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
        >
          {syncing ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <History className="h-3.5 w-3.5 text-violet-400" />
          )}
          {syncing ? 'Eşitleniyor...' : 'Antigravity Geçmişini Eşitle'}
        </button>
        <button
          onClick={onOpenSettings}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700/80 bg-slate-900/80 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-500/40 hover:bg-slate-800 cursor-pointer"
        >
          <KeyRound className="h-3.5 w-3.5 text-cyan-400" />
          API Ayarları ({isLive ? 'Bağlı' : 'Anahtar Ekle'})
        </button>
      </div>
    </aside>
  );
}

import { Trash2, Zap } from 'lucide-react';
import type { MemoryEvent, MemoryRecord } from '../types';

interface Props {
  memories: MemoryRecord[];
  events: MemoryEvent[];
  onDeleteMemory: (id: string) => void;
}

const EVENT_BADGE: Record<string, string> = {
  ADD: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30',
  CONFLICT_RESOLVED: 'bg-violet-500/15 text-violet-300 ring-violet-500/40',
  UPDATE: 'bg-cyan-500/15 text-cyan-300 ring-cyan-500/30',
  DELETE: 'bg-rose-500/15 text-rose-300 ring-rose-500/30',
};

export function MemoryBank({ memories, events, onDeleteMemory }: Props) {
  const activeMemories = memories.filter((m) => m.status === 'active');
  const supersededMemories = memories.filter((m) => m.status === 'superseded');

  return (
    <div className="flex h-full flex-col overflow-y-auto p-4 space-y-5">
      {/* Memories List */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          <span>Kalıcı Anılar ({activeMemories.length} aktif)</span>
          {supersededMemories.length > 0 && (
            <span className="text-violet-300">{supersededMemories.length} güncellendi</span>
          )}
        </div>

        {memories.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
            Henüz kayıtlı anı yok.
          </div>
        ) : (
          memories.map((m) => {
            const isSuperseded = m.status === 'superseded';
            return (
              <div
                key={m.id}
                className={`group rounded-xl border p-3 transition ${
                  isSuperseded
                    ? 'border-slate-800/60 bg-slate-950/50 opacity-70'
                    : 'border-slate-800 bg-slate-900/70'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-md bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                      {m.category}
                    </span>
                    {m.source_session_title && (
                      <span className="text-[10px] text-slate-400">{m.source_session_title}</span>
                    )}
                    {isSuperseded && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-medium text-violet-300 ring-1 ring-violet-500/30">
                        <Zap className="h-2.5 w-2.5" />
                        Güncellendi
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    title="Anıyı sil"
                    onClick={() => onDeleteMemory(m.id)}
                    className="rounded-lg p-1 text-slate-500 opacity-0 transition hover:bg-rose-500/15 hover:text-rose-400 group-hover:opacity-100 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <p
                  className={`mt-1.5 text-xs leading-relaxed ${
                    isSuperseded ? 'line-through text-slate-400' : 'text-slate-200'
                  }`}
                >
                  {m.content}
                </p>

                {m.entities.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {m.entities.map((ent) => (
                      <span
                        key={ent}
                        className="rounded-full bg-slate-800/80 px-2 py-0.5 text-[10px] text-slate-300"
                      >
                        #{ent}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Chronological Agent Action Log */}
      <div className="space-y-2 border-t border-slate-800/80 pt-4">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Ajan İşlem Günlüğü ({events.length})
        </div>
        {events.length === 0 ? (
          <p className="text-xs text-slate-500">Henüz ajan işlemi yok.</p>
        ) : (
          <div className="space-y-2">
            {events.slice(0, 25).map((ev) => (
              <div
                key={ev.id}
                className="rounded-lg border border-slate-800/70 bg-slate-950/70 p-2.5 text-[11px]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`rounded-md px-1.5 py-0.5 font-mono text-[10px] font-semibold ring-1 ${
                      EVENT_BADGE[ev.action] || 'bg-slate-800 text-slate-300 ring-slate-700'
                    }`}
                  >
                    {ev.action}
                  </span>
                  <span className="font-mono text-[10px] text-slate-500">
                    {new Date(ev.created_at * 1000).toLocaleTimeString('tr-TR', {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
                <p className="mt-1.5 leading-relaxed text-slate-300">{ev.detail}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

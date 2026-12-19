import { useEffect, useRef, useState } from 'react';
import { Brain, Loader2, Send, Sparkles, Zap } from 'lucide-react';
import type { ChatMessage, RecalledMemory, Session } from '../types';

interface Props {
  session: Session | null;
  messages: ChatMessage[];
  sending: boolean;
  hasOtherSessionsWithMemory: boolean;
  selectedMessageId: string | null;
  onSend: (text: string) => Promise<void>;
  onSelectTrace: (messageId: string, recalled: RecalledMemory[]) => void;
  onCreateNewSession: () => void;
}

const DEMO_STEP_1 =
  'Ben matematik öğrencisiyim, PyTorch ile yapay zeka çalışıyorum ve diferansiyel denklemler sınavım cuma günü.';
const DEMO_STEP_2 =
  'Önceki sohbette bahsettiğim sınav ve proje hakkında bana çalışma planı çıkar.';
const DEMO_STEP_3 =
  'Bu arada diferansiyel denklemler sınavım pazartesiye ertelendi, hafızayı güncelle.';

export function ChatPane({
  session,
  messages,
  sending,
  hasOtherSessionsWithMemory,
  selectedMessageId,
  onSend,
  onSelectTrace,
  onCreateNewSession,
}: Props) {
  const [input, setInput] = useState('');
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, sending]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || sending) return;
    setInput('');
    await onSend(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      const trimmed = input.trim();
      if (!trimmed || sending) return;
      setInput('');
      void onSend(trimmed);
    }
  };

  return (
    <section className="flex h-full min-w-0 flex-1 flex-col bg-[#0B0F19]">
      {/* Header */}
      <header className="flex items-center justify-between border-b border-slate-800/80 px-5 py-3.5">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-100">
            {session?.title || 'Yeni Sohbet'}
          </h2>
          <p className="text-[11px] text-slate-400">
            {hasOtherSessionsWithMemory
              ? 'Çapraz-sohbet hafızası aktif — önceki sohbetler otomatik bağlanıyor'
              : 'Paylaştığın bilgiler çıkarılıp sonraki sohbetler için hafızaya alınır'}
          </p>
        </div>
        <button
          type="button"
          onClick={onCreateNewSession}
          className="rounded-lg border border-slate-700/80 bg-slate-900/70 px-3 py-1.5 text-[11px] font-medium text-cyan-300 transition hover:border-cyan-500/40 hover:bg-slate-800 cursor-pointer"
        >
          + Yeni Sohbette Test Et
        </button>
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">
        {messages.length === 0 ? (
          <div className="mx-auto mt-8 max-w-xl rounded-2xl border border-slate-800/90 bg-[#111827]/70 p-6">
            <div className="flex items-center gap-2 text-cyan-300">
              <Sparkles className="h-4 w-4" />
              <span className="text-xs font-semibold uppercase tracking-wider">
                Hızlı Çapraz-Sohbet Demo Akışı
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Ajanın sohbetten sohbete nasıl hatırladığını ve çelişkileri nasıl güncellediğini 3 adımda dene:
            </p>
            <div className="mt-4 space-y-2.5">
              <button
                type="button"
                onClick={() => setInput(DEMO_STEP_1)}
                className="w-full rounded-xl border border-slate-800 bg-slate-900/80 p-3 text-left transition hover:border-cyan-500/40 hover:bg-slate-800/80 cursor-pointer"
              >
                <span className="text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                  1. Adım — İlk Sohbette Bilgi Öğret
                </span>
                <p className="mt-1 text-xs text-slate-200">{DEMO_STEP_1}</p>
              </button>

              <button
                type="button"
                onClick={() => setInput(DEMO_STEP_2)}
                className="w-full rounded-xl border border-slate-800 bg-slate-900/80 p-3 text-left transition hover:border-violet-500/40 hover:bg-slate-800/80 cursor-pointer"
              >
                <span className="text-[10px] font-semibold uppercase tracking-wider text-violet-400">
                  2. Adım — "+ Yeni Sohbet" Açıp Bunu Sor
                </span>
                <p className="mt-1 text-xs text-slate-200">{DEMO_STEP_2}</p>
              </button>

              <button
                type="button"
                onClick={() => setInput(DEMO_STEP_3)}
                className="w-full rounded-xl border border-slate-800 bg-slate-900/80 p-3 text-left transition hover:border-emerald-500/40 hover:bg-slate-800/80 cursor-pointer"
              >
                <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-400">
                  3. Adım — Çelişki Çözümünü Tetikle
                </span>
                <p className="mt-1 text-xs text-slate-200">{DEMO_STEP_3}</p>
              </button>
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === 'user';
            const crossCount = msg.recalled?.filter((r) => r.is_cross_session).length ?? 0;
            const totalRecalled = msg.recalled?.length ?? 0;
            const conflictCount =
              msg.events?.filter((ev) => ev.action === 'CONFLICT_RESOLVED').length ?? 0;
            const addCount = msg.events?.filter((ev) => ev.action === 'ADD').length ?? 0;
            const isSelected = selectedMessageId === msg.id;

            return (
              <div key={msg.id} className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
                {!isUser && (totalRecalled > 0 || addCount > 0 || conflictCount > 0) && (
                  <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                    {totalRecalled > 0 && (
                      <button
                        type="button"
                        onClick={() => onSelectTrace(msg.id, msg.recalled)}
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium transition cursor-pointer ${
                          isSelected
                            ? 'bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/60'
                            : 'bg-slate-800/90 text-cyan-300 ring-1 ring-slate-700 hover:ring-cyan-500/40'
                        }`}
                      >
                        <Brain className="h-3 w-3" />
                        {crossCount > 0
                          ? `Önceki sohbetlerden ${crossCount} anı hatırlandı`
                          : `${totalRecalled} anı hatırlandı`}
                      </button>
                    )}
                    {addCount > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 ring-1 ring-emerald-500/30">
                        +{addCount} yeni anı
                      </span>
                    )}
                    {conflictCount > 0 && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-violet-500/15 px-2.5 py-1 text-[11px] font-medium text-violet-300 ring-1 ring-violet-500/40">
                        <Zap className="h-3 w-3" />
                        {conflictCount} çelişki çözüldü
                      </span>
                    )}
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs leading-relaxed whitespace-pre-wrap ${
                    isUser
                      ? 'bg-cyan-500/15 text-slate-100 ring-1 ring-cyan-500/30'
                      : 'bg-[#111827] text-slate-200 ring-1 ring-slate-800'
                  }`}
                >
                  {msg.content}
                </div>
              </div>
            );
          })
        )}

        {sending && (
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
            <span>Hafıza taranıyor, Gemini yanıtlıyor ve bilgi grafı güncelleniyor...</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <form onSubmit={handleSubmit} className="border-t border-slate-800/80 p-4">
        <div className="flex items-end gap-2 rounded-2xl border border-slate-800 bg-[#111827] p-2 focus-within:border-cyan-500/50">
          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Bir şey yaz veya önceki sohbetlerden bir konu sor... (Enter: gönder)"
            className="max-h-36 min-h-[44px] flex-1 resize-none bg-transparent px-2 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-cyan-500 text-slate-950 transition hover:bg-cyan-400 disabled:opacity-40 cursor-pointer"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </form>
    </section>
  );
}

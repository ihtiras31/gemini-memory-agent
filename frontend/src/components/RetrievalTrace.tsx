import { useState } from 'react';
import { Search, SlidersHorizontal } from 'lucide-react';
import type { RecalledMemory, ScoringWeights } from '../types';

interface Props {
  tracedMemories: RecalledMemory[];
  weights: ScoringWeights;
  onChangeWeights: (w: ScoringWeights) => void;
  onLiveSearch: (query: string) => Promise<void>;
  searching: boolean;
}

export function RetrievalTrace({
  tracedMemories,
  weights,
  onChangeWeights,
  onLiveSearch,
  searching,
}: Props) {
  const [searchQuery, setSearchQuery] = useState('');

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    await onLiveSearch(searchQuery.trim());
  };

  return (
    <div className="flex h-full flex-col overflow-y-auto p-4 space-y-4">
      {/* Live Retrieval Search */}
      <form onSubmit={handleSearch} className="space-y-2">
        <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Canlı Hafıza Sorgulama Testi
        </label>
        <div className="flex gap-1.5">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Örn: sınavım ne zaman?"
              className="w-full rounded-xl border border-slate-800 bg-slate-950/90 py-2 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-600 focus:border-cyan-500/60 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={searching || !searchQuery.trim()}
            className="rounded-xl bg-slate-800 px-3 text-xs font-medium text-cyan-300 ring-1 ring-slate-700 hover:bg-slate-700 disabled:opacity-40 cursor-pointer"
          >
            {searching ? '...' : 'Ara'}
          </button>
        </div>
      </form>

      {/* Mathematical Scoring Sliders */}
      <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-3 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-200">
            <SlidersHorizontal className="h-3.5 w-3.5 text-cyan-400" />
            <span>Skor Parametreleri</span>
          </div>
          <button
            type="button"
            onClick={() =>
              onChangeWeights({ alpha: 0.55, beta: 0.25, gamma: 0.20, decay_lambda: 0.05 })
            }
            className="text-[10px] text-cyan-400 hover:underline cursor-pointer"
          >
            Sıfırla
          </button>
        </div>

        <p className="font-mono text-[10px] text-slate-400">
          Score = α·Sim + β·e^(-λΔt)·Imp + γ·Graph
        </p>

        <div className="space-y-2 text-[11px]">
          <SliderRow
            label="α Anlamsal"
            value={weights.alpha}
            max={1}
            step={0.05}
            color="accent-cyan-400"
            onChange={(v) => onChangeWeights({ ...weights, alpha: v })}
          />
          <SliderRow
            label="β Güncellik"
            value={weights.beta}
            max={1}
            step={0.05}
            color="accent-emerald-400"
            onChange={(v) => onChangeWeights({ ...weights, beta: v })}
          />
          <SliderRow
            label="γ Graf"
            value={weights.gamma}
            max={1}
            step={0.05}
            color="accent-violet-400"
            onChange={(v) => onChangeWeights({ ...weights, gamma: v })}
          />
          <SliderRow
            label="λ Unutma Hızı"
            value={weights.decay_lambda}
            max={0.5}
            step={0.01}
            color="accent-amber-400"
            onChange={(v) => onChangeWeights({ ...weights, decay_lambda: v })}
          />
        </div>
      </div>

      {/* Recalled Memory Cards */}
      <div className="space-y-2.5">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Hatırlama İzi ({tracedMemories.length})
        </div>

        {tracedMemories.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
            Henüz bu mesaj için hatırlanan bir anı yok. Farklı bir sohbetten soru sorduğunda skor kırılımı burada görünür.
          </div>
        ) : (
          tracedMemories.map((m) => (
            <div
              key={m.id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-slate-300">
                    {m.source_session_title}
                  </span>
                  {m.is_cross_session && (
                    <span className="rounded-md bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-300 ring-1 ring-cyan-500/30">
                      Çapraz-Sohbet
                    </span>
                  )}
                </div>
                <span className="font-mono text-xs font-semibold text-cyan-300">
                  {m.total_score.toFixed(3)}
                </span>
              </div>

              <p className="text-xs leading-relaxed text-slate-200">{m.content}</p>

              {/* Component Score Bars */}
              <div className="space-y-1.5 pt-1">
                <ScoreBar label="Anlamsal (α)" value={m.semantic_score} barClass="bg-cyan-400" />
                <ScoreBar label="Güncellik (β)" value={m.decay_score} barClass="bg-emerald-400" />
                <ScoreBar label="Graf (γ)" value={m.graph_boost} barClass="bg-violet-400" />
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

function SliderRow({
  label,
  value,
  max,
  step,
  color,
  onChange,
}: {
  label: string;
  value: number;
  max: number;
  step: number;
  color: string;
  onChange: (val: number) => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-24 shrink-0 text-slate-300">{label}</span>
      <input
        type="range"
        min={0}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className={`h-1.5 flex-1 cursor-pointer ${color}`}
      />
      <span className="w-9 text-right font-mono text-slate-300">{value.toFixed(2)}</span>
    </div>
  );
}

function ScoreBar({
  label,
  value,
  barClass,
}: {
  label: string;
  value: number;
  barClass: string;
}) {
  const pct = Math.max(0, Math.min(100, Math.round(value * 100)));
  return (
    <div className="flex items-center gap-2 text-[10px]">
      <span className="w-20 shrink-0 text-slate-400">{label}</span>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${barClass}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-9 text-right font-mono text-slate-400">{value.toFixed(2)}</span>
    </div>
  );
}

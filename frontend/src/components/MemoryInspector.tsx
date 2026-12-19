import { useState } from 'react';
import { Activity, Database, Network } from 'lucide-react';
import type {
  GraphPayload,
  MemoryEvent,
  MemoryRecord,
  RecalledMemory,
  ScoringWeights,
} from '../types';
import { MemoryBank } from './MemoryBank';
import { MemoryGraph } from './MemoryGraph';
import { RetrievalTrace } from './RetrievalTrace';

interface Props {
  tracedMemories: RecalledMemory[];
  weights: ScoringWeights;
  onChangeWeights: (w: ScoringWeights) => void;
  onLiveSearch: (query: string) => Promise<void>;
  searching: boolean;
  graph: GraphPayload;
  memories: MemoryRecord[];
  events: MemoryEvent[];
  onDeleteMemory: (id: string) => void;
}

type TabKey = 'trace' | 'graph' | 'bank';

export function MemoryInspector(props: Props) {
  const [tab, setTab] = useState<TabKey>('trace');

  return (
    <aside className="flex h-full w-[420px] shrink-0 flex-col border-l border-slate-800/80 bg-[#0F1523]">
      <div className="border-b border-slate-800/80 p-3">
        <div className="grid grid-cols-3 gap-1 rounded-xl bg-slate-950/90 p-1">
          <TabButton
            active={tab === 'trace'}
            onClick={() => setTab('trace')}
            icon={<Activity className="h-3.5 w-3.5" />}
            label="Hatırlama İzi"
          />
          <TabButton
            active={tab === 'graph'}
            onClick={() => setTab('graph')}
            icon={<Network className="h-3.5 w-3.5" />}
            label="Hafıza Grafı"
          />
          <TabButton
            active={tab === 'bank'}
            onClick={() => setTab('bank')}
            icon={<Database className="h-3.5 w-3.5" />}
            label="Anılar"
          />
        </div>
      </div>

      <div className="min-h-0 flex-1">
        {tab === 'trace' && (
          <RetrievalTrace
            tracedMemories={props.tracedMemories}
            weights={props.weights}
            onChangeWeights={props.onChangeWeights}
            onLiveSearch={props.onLiveSearch}
            searching={props.searching}
          />
        )}
        {tab === 'graph' && <MemoryGraph graph={props.graph} />}
        {tab === 'bank' && (
          <MemoryBank
            memories={props.memories}
            events={props.events}
            onDeleteMemory={props.onDeleteMemory}
          />
        )}
      </div>
    </aside>
  );
}

function TabButton({
  active,
  onClick,
  icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center justify-center gap-1.5 rounded-lg px-2 py-2 text-[11px] font-medium transition cursor-pointer ${
        active
          ? 'bg-slate-800 text-cyan-300 shadow-sm'
          : 'text-slate-400 hover:text-slate-200'
      }`}
    >
      {icon}
      <span>{label}</span>
    </button>
  );
}

import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { ChatPane } from './components/ChatPane';
import { MemoryInspector } from './components/MemoryInspector';
import { SessionSidebar } from './components/SessionSidebar';
import { SettingsModal } from './components/SettingsModal';
import type {
  ChatMessage,
  GraphPayload,
  HealthStatus,
  MemoryEvent,
  MemoryRecord,
  RecalledMemory,
  ScoringWeights,
  Session,
} from './types';

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [events, setEvents] = useState<MemoryEvent[]>([]);
  const [graph, setGraph] = useState<GraphPayload>({ nodes: [], edges: [] });

  const [tracedMemories, setTracedMemories] = useState<RecalledMemory[]>([]);
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(null);
  const [weights, setWeights] = useState<ScoringWeights>({
    alpha: 0.55,
    beta: 0.25,
    gamma: 0.20,
    decay_lambda: 0.05,
  });

  const [sending, setSending] = useState(false);
  const [searching, setSearching] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const refreshObservatory = useCallback(async () => {
    const [h, sList, memList, evList, g] = await Promise.all([
      api.getHealth(),
      api.listSessions(),
      api.listMemories('all'),
      api.getEvents(),
      api.getGraph(),
    ]);
    setHealth(h);
    setSessions(sList);
    setMemories(memList);
    setEvents(evList);
    setGraph(g);
    return sList;
  }, []);

  const loadSessionMessages = useCallback(async (sessionId: string) => {
    const data = await api.getSessionMessages(sessionId);
    setMessages(data.messages);
    const lastAssistantWithRecall = [...data.messages]
      .reverse()
      .find((m) => m.role === 'assistant' && m.recalled && m.recalled.length > 0);
    if (lastAssistantWithRecall) {
      setSelectedMessageId(lastAssistantWithRecall.id);
      setTracedMemories(lastAssistantWithRecall.recalled);
    } else {
      setSelectedMessageId(null);
      setTracedMemories([]);
    }
  }, []);

  useEffect(() => {
    (async () => {
      const sList = await refreshObservatory();
      if (sList.length > 0) {
        setActiveSessionId(sList[0].id);
        await loadSessionMessages(sList[0].id);
      } else {
        const created = await api.createSession('İlk Sohbet');
        setSessions([created]);
        setActiveSessionId(created.id);
        setMessages([]);
      }
    })();
  }, [refreshObservatory, loadSessionMessages]);

  const handleSelectSession = async (sessionId: string) => {
    setActiveSessionId(sessionId);
    await loadSessionMessages(sessionId);
  };

  const handleCreateSession = async () => {
    const nextNumber = sessions.length + 1;
    const created = await api.createSession(`Sohbet ${nextNumber}`);
    setSessions((prev) => [created, ...prev]);
    setActiveSessionId(created.id);
    setMessages([]);
    setSelectedMessageId(null);
    setTracedMemories([]);
  };

  const handleDeleteSession = async (sessionId: string) => {
    await api.deleteSession(sessionId);
    const sList = await refreshObservatory();
    if (activeSessionId === sessionId) {
      if (sList.length > 0) {
        setActiveSessionId(sList[0].id);
        await loadSessionMessages(sList[0].id);
      } else {
        const created = await api.createSession('Yeni Sohbet');
        setSessions([created]);
        setActiveSessionId(created.id);
        setMessages([]);
      }
    }
  };

  const handleSendMessage = async (text: string) => {
    if (!activeSessionId) return;
    setSending(true);
    try {
      const resp = await api.sendMessage(activeSessionId, text, weights);
      const assistantWithEvents: ChatMessage = {
        ...resp.assistant_message,
        events: resp.events,
      };
      setMessages((prev) => [...prev, resp.user_message, assistantWithEvents]);
      setSelectedMessageId(resp.assistant_message.id);
      setTracedMemories(resp.recalled);
      await refreshObservatory();
    } finally {
      setSending(false);
    }
  };

  const handleLiveSearch = async (query: string) => {
    setSearching(true);
    try {
      const res = await api.searchMemories(query, weights, activeSessionId ?? undefined);
      setSelectedMessageId(null);
      setTracedMemories(res.results);
    } finally {
      setSearching(false);
    }
  };

  const handleDeleteMemory = async (memoryId: string) => {
    await api.deleteMemory(memoryId);
    await refreshObservatory();
  };

  const handleSaveApiKey = async (apiKey: string, persist: boolean) => {
    await api.saveApiKey(apiKey, persist);
    await refreshObservatory();
  };

  const handleSyncAntigravity = async () => {
    setSyncing(true);
    try {
      await api.syncAntigravity();
      await refreshObservatory();
    } finally {
      setSyncing(false);
    }
  };

  const activeSession = sessions.find((s) => s.id === activeSessionId) ?? null;
  const hasOtherSessionsWithMemory = memories.some(
    (m) => m.status === 'active' && m.source_session_id !== activeSessionId
  );

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#0B0F19] text-slate-100">
      <SessionSidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        health={health}
        syncing={syncing}
        onSelectSession={handleSelectSession}
        onCreateSession={handleCreateSession}
        onDeleteSession={handleDeleteSession}
        onOpenSettings={() => setSettingsOpen(true)}
        onSyncAntigravity={handleSyncAntigravity}
      />

      <ChatPane
        session={activeSession}
        messages={messages}
        sending={sending}
        hasOtherSessionsWithMemory={hasOtherSessionsWithMemory}
        selectedMessageId={selectedMessageId}
        onSend={handleSendMessage}
        onSelectTrace={(msgId, recalled) => {
          setSelectedMessageId(msgId);
          setTracedMemories(recalled);
        }}
        onCreateNewSession={handleCreateSession}
      />

      <MemoryInspector
        tracedMemories={tracedMemories}
        weights={weights}
        onChangeWeights={setWeights}
        onLiveSearch={handleLiveSearch}
        searching={searching}
        graph={graph}
        memories={memories}
        events={events}
        onDeleteMemory={handleDeleteMemory}
      />

      <SettingsModal
        isOpen={settingsOpen}
        isLive={health?.mode === 'live'}
        onClose={() => setSettingsOpen(false)}
        onSave={handleSaveApiKey}
      />
    </div>
  );
}

export default App;

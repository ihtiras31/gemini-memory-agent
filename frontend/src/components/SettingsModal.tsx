import { useState } from 'react';
import { KeyRound, X } from 'lucide-react';

interface Props {
  isOpen: boolean;
  isLive: boolean;
  onClose: () => void;
  onSave: (apiKey: string, persist: boolean) => Promise<void>;
}

export function SettingsModal({ isOpen, isLive, onClose, onSave }: Props) {
  const [apiKey, setApiKey] = useState('');
  const [persist, setPersist] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSave(apiKey, persist);
      setApiKey('');
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Kaydedilemedi');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#111827] p-5 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-cyan-400" />
            <h2 className="text-sm font-semibold text-slate-100">Gemini API Ayarları</h2>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-2 text-xs leading-relaxed text-slate-400">
          Şu anki durum:{' '}
          <span className={isLive ? 'font-semibold text-emerald-400' : 'font-semibold text-amber-300'}>
            {isLive ? 'Live Gemini API Aktif' : 'Yerel Demo Modu'}
          </span>
          . Google AI Studio üzerinden aldığın <code className="text-cyan-300">GEMINI_API_KEY</code> anahtarını
          girerek gerçek Gemini akıl yürütme ve <code className="text-cyan-300">gemini-embedding-001</code> vektörlerini
          etkinleştirebilirsin.
        </p>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-300">GEMINI_API_KEY</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="AIza... (boş bırakıp kaydedersen Demo Moduna döner)"
              className="mt-1.5 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={persist}
              onChange={(e) => setPersist(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 accent-cyan-500"
            />
            Kök dizindeki <code className="text-slate-400">.env</code> dosyasına kaydet
          </label>

          {error && <p className="text-xs text-rose-400">{error}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800 cursor-pointer"
            >
              İptal
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50 cursor-pointer"
            >
              {saving ? 'Kaydediliyor...' : 'Kaydet ve Uygula'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

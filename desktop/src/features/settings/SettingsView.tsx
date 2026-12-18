import { Database, KeyRound, Mic, Shield, Sliders, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { useCopilotStore } from '../../stores/useCopilotStore';

export function SettingsView() {
  const settings = useCopilotStore((s) => s.settings);
  const dbStats = useCopilotStore((s) => s.dbStats);
  const permissions = useCopilotStore((s) => s.permissions);
  const audioDevices = useCopilotStore((s) => s.audioDevices);
  const opacity = useCopilotStore((s) => s.opacity);
  const alwaysOnTop = useCopilotStore((s) => s.alwaysOnTop);
  const compactMode = useCopilotStore((s) => s.compactMode);

  const refreshSettingsAndUsage = useCopilotStore((s) => s.refreshSettingsAndUsage);
  const refreshAudioSystem = useCopilotStore((s) => s.refreshAudioSystem);
  const refreshSessions = useCopilotStore((s) => s.refreshSessions);
  const refreshKnowledge = useCopilotStore((s) => s.refreshKnowledge);
  const refreshHealth = useCopilotStore((s) => s.refreshHealth);
  const setWindowFlags = useCopilotStore((s) => s.setWindowFlags);

  const [apiKeyInput, setApiKeyInput] = useState('');
  const [responsesModel, setResponsesModel] = useState('gpt-4o');
  const [fastModel, setFastModel] = useState('gpt-4o-mini');
  const [sttProvider, setSttProvider] = useState('openai');
  const [sttModel, setSttModel] = useState('gpt-4o-mini-transcribe');
  const [embModel, setEmbModel] = useState('text-embedding-3-small');
  const [micId, setMicId] = useState('');
  const [sysId, setSysId] = useState('');
  const [requireConsent, setRequireConsent] = useState(true);
  const [autoGenerate, setAutoGenerate] = useState(true);
  const [shortcuts, setShortcuts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<string | null>(null);
  const [confirmPurge, setConfirmPurge] = useState(false);

  useEffect(() => {
    if (!settings) return;
    setResponsesModel(settings.openai_responses_model);
    setFastModel(settings.openai_fast_model);
    setSttProvider(settings.openai_transcription_provider);
    setSttModel(settings.openai_transcription_model);
    setEmbModel(settings.openai_embedding_model);
    setMicId(settings.mic_device_id || '');
    setSysId(settings.system_audio_device_id || '');
    setRequireConsent(settings.require_explicit_audio_consent);
    setAutoGenerate(settings.auto_generate_answers);
    setShortcuts(settings.shortcuts || {});
  }, [settings]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, unknown> = {
      openai_responses_model: responsesModel,
      openai_fast_model: fastModel,
      openai_transcription_provider: sttProvider,
      openai_transcription_model: sttModel,
      openai_embedding_model: embModel,
      mic_device_id: micId || null,
      system_audio_device_id: sysId || null,
      require_explicit_audio_consent: requireConsent,
      auto_generate_answers: autoGenerate,
      window_opacity: opacity,
      always_on_top: alwaysOnTop,
      compact_mode: compactMode,
      shortcuts,
    };
    if (apiKeyInput.trim()) {
      payload.openai_api_key = apiKeyInput.trim();
    }
    await api.updateSettings(payload);
    if (window.copilotAPI?.shortcuts) {
      await window.copilotAPI.shortcuts.update(shortcuts);
    }
    setApiKeyInput('');
    await Promise.all([refreshSettingsAndUsage(), refreshHealth()]);
    setFeedback('Settings saved securely on Python backend (127.0.0.1:8765).');
  };

  const handleOpacityChange = async (val: number) => {
    setWindowFlags({ opacity: val });
    await window.copilotAPI?.window.setOpacity(val);
  };

  const handleToggleTop = async (val: boolean) => {
    setWindowFlags({ alwaysOnTop: val });
    await window.copilotAPI?.window.setAlwaysOnTop(val);
  };

  const handleToggleCompact = async (val: boolean) => {
    setWindowFlags({ compactMode: val });
    await window.copilotAPI?.window.setCompact(val);
  };

  const handlePurge = async () => {
    await api.purgeLocalData(false, false);
    setConfirmPurge(false);
    await Promise.all([refreshSessions(), refreshKnowledge(), refreshSettingsAndUsage()]);
    setFeedback('All local sessions, transcripts, uploaded documents, vectors, and usage logs deleted.');
  };

  const micDevices = audioDevices.filter((d) => d.kind === 'microphone');
  const sysDevices = audioDevices.filter((d) => d.kind === 'system_audio');

  return (
    <div className="scroll-area stack-md">
      {feedback && (
        <div className="card" style={{ borderColor: 'var(--accent-emerald)', padding: '8px 12px' }}>
          {feedback}
        </div>
      )}

      <form onSubmit={(e) => void handleSaveSettings(e)} className="stack-md">
        {/* OpenAI Config */}
        <div className="card stack-md">
          <div className="card-header" style={{ marginBottom: 0 }}>
            <div className="row">
              <KeyRound size={15} color="var(--accent-cyan)" />
              <h3 className="card-title">OpenAI Responses API &amp; Model Configuration</h3>
            </div>
            <span className={`pill ${settings?.openai_configured ? 'pill-emerald' : 'pill-amber'}`}>
              {settings?.openai_configured
                ? `Key Stored (${settings.openai_api_key_masked})`
                : 'Not Configured'}
            </span>
          </div>

          <div className="muted">
            API keys are stored exclusively in the local Python backend and never enter the Electron
            renderer process. Note: audio and transcripts sent to OpenAI are processed by OpenAI.
          </div>

          <div>
            <label className="label" htmlFor="set-openai-key">
              Update OpenAI API Key (write-only)
            </label>
            <input
              id="set-openai-key"
              type="password"
              className="input"
              placeholder="sk-... (leave blank to keep existing key)"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
            />
          </div>

          <div className="grid-3">
            <div>
              <label className="label">Responses API Model</label>
              <input
                className="input"
                value={responsesModel}
                onChange={(e) => setResponsesModel(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Fast / Analytics Model</label>
              <input
                className="input"
                value={fastModel}
                onChange={(e) => setFastModel(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Embedding Model</label>
              <input
                className="input"
                value={embModel}
                onChange={(e) => setEmbModel(e.target.value)}
              />
            </div>
          </div>

          <div className="grid-2">
            <div>
              <label className="label">Transcription Provider</label>
              <input
                className="input"
                value={sttProvider}
                onChange={(e) => setSttProvider(e.target.value)}
              />
            </div>
            <div>
              <label className="label">Transcription Model</label>
              <input
                className="input"
                value={sttModel}
                onChange={(e) => setSttModel(e.target.value)}
              />
            </div>
          </div>
        </div>

        {/* Audio Devices & macOS Permissions */}
        <div className="card stack-md">
          <div className="card-header" style={{ marginBottom: 0 }}>
            <div className="row">
              <Mic size={15} color="var(--accent-emerald)" />
              <h3 className="card-title">macOS Audio Devices &amp; Permissions (macOS 14.2+)</h3>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void refreshAudioSystem()}
            >
              Refresh Devices
            </button>
          </div>

          <div className="grid-2">
            <div className="stack-sm">
              <div className="row-between">
                <span>Microphone Permission:</span>
                <span className="pill">{permissions?.microphone || 'unknown'}</span>
              </div>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() =>
                  void window.copilotAPI?.audio
                    .requestPermission('mic')
                    .then(() => refreshAudioSystem())
                }
              >
                Request Microphone Permission
              </button>
            </div>

            <div className="stack-sm">
              <div className="row-between">
                <span>System Audio Permission:</span>
                <span className="pill">{permissions?.system_audio || 'unknown'}</span>
              </div>
              <div className="row" style={{ flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() =>
                    void window.copilotAPI?.audio
                      .requestPermission('system')
                      .then(() => refreshAudioSystem())
                  }
                >
                  Request System Audio
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void window.copilotAPI?.audio.openPrivacySettings('system')}
                >
                  Open Privacy Settings
                </button>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div>
              <label className="label">Microphone Input Device</label>
              <select className="select" value={micId} onChange={(e) => setMicId(e.target.value)}>
                <option value="">System Default Microphone</option>
                {micDevices.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.channels}ch · {d.sample_rate}Hz)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="label">System Audio Source (macOS 14.2+ Tap / Loopback)</label>
              <select className="select" value={sysId} onChange={(e) => setSysId(e.target.value)}>
                <option value="">macOS System Audio (CoreAudio Process Tap)</option>
                {sysDevices.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Desktop Window & Shortcuts */}
        <div className="card stack-md">
          <div className="row">
            <Sliders size={15} color="var(--accent-indigo)" />
            <h3 className="card-title">Window Behavior &amp; Global Keyboard Shortcuts</h3>
          </div>

          <div className="grid-3">
            <div>
              <label className="label">Window Opacity ({Math.round(opacity * 100)}%)</label>
              <input
                type="range"
                min={0.35}
                max={1.0}
                step={0.01}
                value={opacity}
                onChange={(e) => void handleOpacityChange(Number(e.target.value))}
                style={{ width: '100%' }}
              />
            </div>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={alwaysOnTop}
                onChange={(e) => void handleToggleTop(e.target.checked)}
              />
              <span>Always On Top (Floating)</span>
            </label>
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={compactMode}
                onChange={(e) => void handleToggleCompact(e.target.checked)}
              />
              <span>Compact HUD Mode</span>
            </label>
          </div>

          <div className="grid-2">
            {Object.entries(shortcuts).map(([k, val]) => (
              <div key={k}>
                <label className="label">{k}</label>
                <input
                  className="input mono"
                  value={val}
                  onChange={(e) => setShortcuts({ ...shortcuts, [k]: e.target.value })}
                />
              </div>
            ))}
          </div>
        </div>

        {/* Privacy & Consent */}
        <div className="card stack-sm">
          <div className="row">
            <Shield size={15} color="var(--accent-amber)" />
            <h3 className="card-title">Privacy &amp; Audio Consent</h3>
          </div>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={requireConsent}
              onChange={(e) => setRequireConsent(e.target.checked)}
            />
            <span>Require explicit audio consent before capturing microphone or system audio</span>
          </label>
          <label className="row" style={{ cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={autoGenerate}
              onChange={(e) => setAutoGenerate(e.target.checked)}
            />
            <span>Automatically generate Answers when a new interviewer question is detected</span>
          </label>
        </div>

        <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>
          Save All Settings
        </button>
      </form>

      {/* Database Management & Deletion */}
      <div className="card stack-md">
        <div className="row-between">
          <div className="row">
            <Database size={15} color="var(--accent-cyan)" />
            <h3 className="card-title">Local Database &amp; Data Deletion</h3>
          </div>
          <span className="pill pill-emerald">
            Raw Audio Files On Disk: {dbStats?.raw_audio_files_on_disk ?? 0}
          </span>
        </div>

        {dbStats && (
          <div className="grid-4">
            <div className="pill">Sessions: {dbStats.sessions}</div>
            <div className="pill">Transcripts: {dbStats.transcripts}</div>
            <div className="pill">Questions: {dbStats.questions}</div>
            <div className="pill">Answers: {dbStats.answers}</div>
            <div className="pill">Notes: {dbStats.notes}</div>
            <div className="pill">Documents: {dbStats.documents}</div>
            <div className="pill">Chunks: {dbStats.chunks}</div>
            <div className="pill">Profiles: {dbStats.project_profiles}</div>
          </div>
        )}

        <div className="row" style={{ flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn"
            onClick={() =>
              void api.runMigrations().then(() => {
                setFeedback('Database migrations verified.');
                return refreshSettingsAndUsage();
              })
            }
          >
            Run / Verify Migrations
          </button>

          {!confirmPurge ? (
            <button
              type="button"
              className="btn btn-danger"
              onClick={() => setConfirmPurge(true)}
            >
              <Trash2 size={13} /> Delete All Local Records
            </button>
          ) : (
            <div className="row">
              <button type="button" className="btn btn-danger" onClick={() => void handlePurge()}>
                Confirm Permanent Purge
              </button>
              <button type="button" className="btn" onClick={() => setConfirmPurge(false)}>
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

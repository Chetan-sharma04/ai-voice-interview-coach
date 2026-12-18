import { Mic, MicOff, Volume2, VolumeX } from 'lucide-react';
import { api } from '../services/api';
import { useCopilotStore } from '../stores/useCopilotStore';

function dbToPercent(rmsDb: number): number {
  const clamped = Math.max(-72, Math.min(0, rmsDb));
  return Math.round(((clamped + 72) / 72) * 100);
}

export function AudioStatusBar() {
  const activeSession = useCopilotStore((s) => s.activeSession);
  const audioStatus = useCopilotStore((s) => s.audioStatus);
  const audioDevices = useCopilotStore((s) => s.audioDevices);
  const micCapturing = useCopilotStore((s) => s.micCapturing);
  const sysCapturing = useCopilotStore((s) => s.sysCapturing);
  const settings = useCopilotStore((s) => s.settings);
  const setMicCapturing = useCopilotStore((s) => s.setMicCapturing);
  const setSysCapturing = useCopilotStore((s) => s.setSysCapturing);
  const setConsentModalOpen = useCopilotStore((s) => s.setConsentModalOpen);
  const setAudioError = useCopilotStore((s) => s.setAudioError);
  const refreshSettingsAndUsage = useCopilotStore((s) => s.refreshSettingsAndUsage);

  const toggleSource = async (source: 'microphone' | 'system_audio') => {
    if (!activeSession) return;
    const isMic = source === 'microphone';
    const currentlyOn = isMic ? micCapturing : sysCapturing;

    if (currentlyOn) {
      await window.copilotAPI?.audio.stopCapture(source);
      if (isMic) setMicCapturing(false);
      else setSysCapturing(false);
      return;
    }

    if (!activeSession.audio_consent_granted) {
      setConsentModalOpen(true);
      return;
    }

    if (!window.copilotAPI?.audio) {
      setAudioError({
        source,
        code: 'ELECTRON_IPC_UNAVAILABLE',
        message: 'Native macOS audio capture requires running inside the Electron desktop app.',
        recoverable: true,
      });
      return;
    }

    const deviceId = isMic ? settings?.mic_device_id : settings?.system_audio_device_id;
    const res = await window.copilotAPI.audio.startCapture(source, deviceId);
    if (res.started) {
      if (isMic) setMicCapturing(true);
      else setSysCapturing(true);
    }
  };

  const changeSystemAudioBackend = async (deviceId: string) => {
    await api.updateSettings({ system_audio_device_id: deviceId || null });
    await refreshSettingsAndUsage();
    if (sysCapturing && window.copilotAPI?.audio) {
      await window.copilotAPI.audio.stopCapture('system_audio');
      const res = await window.copilotAPI.audio.startCapture('system_audio', deviceId || null);
      setSysCapturing(Boolean(res.started));
    }
  };

  const mic = audioStatus.microphone;
  const sys = audioStatus.system_audio;
  const anyCapturing = micCapturing || sysCapturing;
  const sysDevices = audioDevices.filter((d) => d.kind === 'system_audio');

  const grantQuickConsent = async () => {
    if (!activeSession) return;
    const updated = await api.updateSession(activeSession.id, { audio_consent_granted: true });
    useCopilotStore.setState((st) =>
      st.activeSession ? { activeSession: { ...st.activeSession, ...updated } } : st
    );
  };

  return (
    <div className="card stack-sm" style={{ padding: '10px 12px' }}>
      <div className="row-between" style={{ flexWrap: 'wrap' }}>
        <div className="row" style={{ flexWrap: 'wrap' }}>
          {anyCapturing ? (
            <span className="pill pill-rose">
              <span className="recording-dot" />
              Live Audio Active · In-Memory Only
            </span>
          ) : (
            <span className="pill">Audio Idle · Zero Raw Audio Retained</span>
          )}
          {activeSession && !activeSession.audio_consent_granted && (
            <button type="button" className="btn btn-sm" onClick={() => void grantQuickConsent()}>
              Grant Audio Consent
            </button>
          )}
        </div>

        <div className="row" style={{ flexWrap: 'wrap' }}>
          {sysDevices.length > 0 && (
            <select
              className="select"
              style={{ width: 225, padding: '4px 8px', fontSize: 11.5 }}
              value={settings?.system_audio_device_id || 'macos-process-tap'}
              onChange={(e) => void changeSystemAudioBackend(e.target.value)}
              title="System Audio Capture Method"
            >
              {sysDevices.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            className={`btn btn-sm ${micCapturing ? 'btn-primary' : ''}`}
            disabled={!activeSession || activeSession.status !== 'active'}
            onClick={() => void toggleSource('microphone')}
          >
            {micCapturing ? <Mic size={13} /> : <MicOff size={13} />}
            {micCapturing ? 'Stop Mic' : 'Start Mic'}
          </button>

          <button
            type="button"
            className={`btn btn-sm ${sysCapturing ? 'btn-primary' : ''}`}
            disabled={!activeSession || activeSession.status !== 'active'}
            onClick={() => void toggleSource('system_audio')}
          >
            {sysCapturing ? <Volume2 size={13} /> : <VolumeX size={13} />}
            {sysCapturing ? 'Stop System Audio' : 'Start System Audio'}
          </button>
        </div>
      </div>

      <div className="grid-2">
        <div className="audio-channel-card">
          <div className="row-between">
            <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--accent-emerald)' }}>
              Mic · Candidate
            </span>
            <span className="mono muted" style={{ fontSize: 11 }}>
              {mic.health} · {mic.rms_db.toFixed(0)} dBFS
              {mic.echo_suppressed_frames > 0 ? ` · ${mic.echo_suppressed_frames} echo muted` : ''}
            </span>
          </div>
          <div className="meter-track">
            <div
              className="meter-fill"
              style={{
                width: `${micCapturing ? dbToPercent(mic.rms_db) : 0}%`,
                background: mic.clipping ? 'var(--accent-rose)' : 'var(--accent-emerald)',
              }}
            />
          </div>
        </div>

        <div className="audio-channel-card">
          <div className="row-between">
            <span style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--accent-cyan)' }}>
              System Audio · Interviewer
            </span>
            <span className="mono muted" style={{ fontSize: 11 }}>
              {sys.health} · {sys.rms_db.toFixed(0)} dBFS
            </span>
          </div>
          <div className="meter-track">
            <div
              className="meter-fill"
              style={{
                width: `${sysCapturing ? dbToPercent(sys.rms_db) : 0}%`,
                background: sys.clipping ? 'var(--accent-rose)' : 'var(--accent-cyan)',
              }}
            />
          </div>
          {sysCapturing && sys.rms_db <= -95 && (
            <span className="muted" style={{ fontSize: 10.5, color: 'var(--accent-amber)' }}>
              0 dB signal: if audio is playing, grant System Audio permission or switch to
              ScreenCaptureKit in the dropdown above.
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

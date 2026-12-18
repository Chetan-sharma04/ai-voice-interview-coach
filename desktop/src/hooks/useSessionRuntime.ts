import { useEffect, useRef } from 'react';
import { SessionWebSocketClient } from '../services/ws';
import { useCopilotStore } from '../stores/useCopilotStore';

export function useSessionRuntime() {
  const activeSessionId = useCopilotStore((s) => s.activeSession?.id ?? null);
  const handleWSEvent = useCopilotStore((s) => s.handleWSEvent);
  const setWsConnected = useCopilotStore((s) => s.setWsConnected);
  const setWindowFlags = useCopilotStore((s) => s.setWindowFlags);
  const setAudioError = useCopilotStore((s) => s.setAudioError);
  const setMicCapturing = useCopilotStore((s) => s.setMicCapturing);
  const setSysCapturing = useCopilotStore((s) => s.setSysCapturing);
  const setWsSender = useCopilotStore((s) => s.setWsSender);
  const pauseActiveSession = useCopilotStore((s) => s.pauseActiveSession);
  const resumeActiveSession = useCopilotStore((s) => s.resumeActiveSession);

  const wsRef = useRef<SessionWebSocketClient | null>(null);

  useEffect(() => {
    const client = new SessionWebSocketClient(handleWSEvent, setWsConnected);
    wsRef.current = client;
    setWsSender((type, payload) => client.send(type, payload));
    return () => {
      setWsSender(null);
      client.disconnect();
      wsRef.current = null;
    };
  }, [handleWSEvent, setWsConnected, setWsSender]);

  useEffect(() => {
    if (!wsRef.current) return;
    if (activeSessionId) {
      wsRef.current.connect(activeSessionId);
    } else {
      wsRef.current.disconnect();
    }
  }, [activeSessionId]);

  useEffect(() => {
    const apiBridge = window.copilotAPI;
    if (!apiBridge) return;

    const unsubs: Array<() => void> = [];

    unsubs.push(
      apiBridge.window.onStateChanged((st) => {
        setWindowFlags({
          alwaysOnTop: st.alwaysOnTop,
          opacity: st.opacity,
          compactMode: st.compactMode,
        });
      })
    );

    unsubs.push(
      apiBridge.audio.onAudioFrame((frame) => {
        wsRef.current?.send('audio.chunk', {
          source: frame.source,
          pcm_b64: frame.pcm_b64,
          timestamp_ms: frame.timestamp_ms,
          sample_rate: frame.sample_rate,
          channels: frame.channels,
          sample_format: 'pcm_s16le',
        });
      })
    );

    unsubs.push(
      apiBridge.audio.onAudioError((err) => {
        setAudioError(err);
        if (err.source === 'microphone') setMicCapturing(false);
        if (err.source === 'system_audio') setSysCapturing(false);
        wsRef.current?.send('audio.control', {
          action: 'error',
          source: err.source,
          code: err.code,
          message: err.message,
        });
      })
    );

    unsubs.push(
      apiBridge.audio.onCaptureStopped((info) => {
        if (info.source === 'microphone') setMicCapturing(false);
        if (info.source === 'system_audio') setSysCapturing(false);
      })
    );

    unsubs.push(
      apiBridge.shortcuts.onTriggered((ev) => {
        if (ev.action === 'toggle_pause_resume') {
          const cur = useCopilotStore.getState().activeSession;
          if (cur?.status === 'active') void pauseActiveSession();
          else if (cur?.status === 'paused') void resumeActiveSession();
        }
      })
    );

    return () => {
      for (const off of unsubs) off();
    };
  }, [
    pauseActiveSession,
    resumeActiveSession,
    setAudioError,
    setMicCapturing,
    setSysCapturing,
    setWindowFlags,
  ]);

  return wsRef;
}

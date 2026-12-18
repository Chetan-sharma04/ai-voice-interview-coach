import { contextBridge, ipcRenderer } from 'electron';

export interface WindowState {
  alwaysOnTop: boolean;
  opacity: number;
  compactMode: boolean;
  visible: boolean;
}

export interface AudioFrameMessage {
  type: 'audio';
  source: 'microphone' | 'system_audio';
  timestamp_ms: number;
  sample_rate: number;
  channels: number;
  pcm_b64: string;
}

export interface AudioErrorMessage {
  type?: string;
  source: 'microphone' | 'system_audio' | 'pipeline';
  code: string;
  message: string;
  recoverable?: boolean;
}

function subscribe<T>(channel: string, cb: (payload: T) => void): () => void {
  const listener = (_event: Electron.IpcRendererEvent, data: T) => cb(data);
  ipcRenderer.on(channel, listener);
  return () => {
    ipcRenderer.removeListener(channel, listener);
  };
}

// Strict contextIsolation bridge: zero Node APIs and zero API secrets exposed to renderer.
contextBridge.exposeInMainWorld('copilotAPI', {
  window: {
    getState: (): Promise<WindowState> => ipcRenderer.invoke('window:get-state'),
    setOpacity: (opacity: number): Promise<WindowState> =>
      ipcRenderer.invoke('window:set-opacity', opacity),
    setAlwaysOnTop: (flag: boolean): Promise<WindowState> =>
      ipcRenderer.invoke('window:set-always-on-top', flag),
    setCompact: (compact: boolean): Promise<WindowState> =>
      ipcRenderer.invoke('window:set-compact', compact),
    toggleVisibility: (): Promise<WindowState> => ipcRenderer.invoke('window:toggle-visibility'),
    onStateChanged: (cb: (state: WindowState) => void) => subscribe('window:state-changed', cb),
  },
  audio: {
    getPermissions: () => ipcRenderer.invoke('audio:get-permissions'),
    requestPermission: (kind: 'mic' | 'system') =>
      ipcRenderer.invoke('audio:request-permission', kind),
    listDevices: () => ipcRenderer.invoke('audio:list-devices'),
    startCapture: (source: 'microphone' | 'system_audio', deviceId?: string | null) =>
      ipcRenderer.invoke('audio:start-capture', { source, deviceId }),
    stopCapture: (source?: 'microphone' | 'system_audio') =>
      ipcRenderer.invoke('audio:stop-capture', source),
    openPrivacySettings: (kind: 'mic' | 'system' = 'system') =>
      ipcRenderer.invoke('audio:open-privacy-settings', kind),
    onAudioFrame: (cb: (frame: AudioFrameMessage) => void) => subscribe('audio:frame', cb),
    onAudioError: (cb: (err: AudioErrorMessage) => void) => subscribe('audio:error', cb),
    onCaptureReady: (cb: (info: Record<string, string>) => void) =>
      subscribe('audio:capture-ready', cb),
    onCaptureStopped: (cb: (info: Record<string, unknown>) => void) =>
      subscribe('audio:capture-stopped', cb),
  },
  shortcuts: {
    get: () => ipcRenderer.invoke('shortcuts:get'),
    update: (cfg: Record<string, string>) => ipcRenderer.invoke('shortcuts:update', cfg),
    onTriggered: (cb: (ev: { action: string }) => void) => subscribe('shortcut:triggered', cb),
  },
  dialog: {
    pickKnowledgeFile: (): Promise<{ filename: string; base64: string } | null> =>
      ipcRenderer.invoke('dialog:pick-knowledge-file'),
  },
  screen: {
    capture: (): Promise<{ ok: boolean; imageBase64?: string; error?: string }> =>
      ipcRenderer.invoke('screen:capture'),
  },
});

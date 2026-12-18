import {
  BarChart3,
  BookOpen,
  History,
  LayoutDashboard,
  Maximize2,
  MessageSquareText,
  Minimize2,
  Pin,
  PinOff,
  Settings,
  X,
} from 'lucide-react';
import { useEffect } from 'react';
import { ConsentModal } from '../components/ConsentModal';
import { AnalyticsView } from '../features/analytics/AnalyticsView';
import { DashboardView } from '../features/dashboard/DashboardView';
import { HistoryView } from '../features/history/HistoryView';
import { InterviewWorkspace } from '../features/interview/InterviewWorkspace';
import { KnowledgeBaseView } from '../features/knowledge-base/KnowledgeBaseView';
import { SettingsView } from '../features/settings/SettingsView';
import { useSessionRuntime } from '../hooks/useSessionRuntime';
import { useCopilotStore } from '../stores/useCopilotStore';
import type { NavTab } from '../types';

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'interview', label: 'Interview', icon: MessageSquareText },
  { id: 'knowledge', label: 'Knowledge Base', icon: BookOpen },
  { id: 'history', label: 'History', icon: History },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function App() {
  useSessionRuntime();

  const activeTab = useCopilotStore((s) => s.activeTab);
  const setActiveTab = useCopilotStore((s) => s.setActiveTab);
  const compactMode = useCopilotStore((s) => s.compactMode);
  const alwaysOnTop = useCopilotStore((s) => s.alwaysOnTop);
  const opacity = useCopilotStore((s) => s.opacity);
  const setWindowFlags = useCopilotStore((s) => s.setWindowFlags);
  const bootstrap = useCopilotStore((s) => s.bootstrap);
  const bannerError = useCopilotStore((s) => s.bannerError);
  const audioError = useCopilotStore((s) => s.audioError);
  const clearError = useCopilotStore((s) => s.clearError);
  const health = useCopilotStore((s) => s.health);
  const micCapturing = useCopilotStore((s) => s.micCapturing);
  const sysCapturing = useCopilotStore((s) => s.sysCapturing);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const toggleCompact = async () => {
    const next = !compactMode;
    setWindowFlags({ compactMode: next });
    await window.copilotAPI?.window.setCompact(next);
  };

  const toggleAlwaysOnTop = async () => {
    const next = !alwaysOnTop;
    setWindowFlags({ alwaysOnTop: next });
    await window.copilotAPI?.window.setAlwaysOnTop(next);
  };

  const recordingActive = micCapturing || sysCapturing;

  return (
    <div
      className="app-shell"
      style={{ background: `rgba(10, 14, 24, ${Math.max(0.75, opacity)})` }}
    >
      {/* Draggable macOS Titlebar */}
      <header className="titlebar">
        <div className="brand-group">
          <span className="brand-title">Interview Copilot</span>
          <span className={`pill ${health?.status === 'ok' ? 'pill-emerald' : 'pill-rose'}`}>
            {health?.status === 'ok' ? '127.0.0.1:8765' : 'Backend Offline'}
          </span>
          {recordingActive && (
            <span className="pill pill-rose">
              <span className="recording-dot" />
              Recording
            </span>
          )}
        </div>

        <div className="titlebar-controls no-drag">
          <button
            type="button"
            className={`icon-btn ${alwaysOnTop ? 'active' : ''}`}
            title="Toggle Always on Top"
            aria-label="Toggle Always on Top"
            onClick={() => void toggleAlwaysOnTop()}
          >
            {alwaysOnTop ? <Pin size={14} /> : <PinOff size={14} />}
          </button>
          <button
            type="button"
            className={`icon-btn ${compactMode ? 'active' : ''}`}
            title={compactMode ? 'Switch to Expanded Workspace' : 'Switch to Compact HUD'}
            aria-label="Toggle Compact Mode"
            onClick={() => void toggleCompact()}
          >
            {compactMode ? <Maximize2 size={14} /> : <Minimize2 size={14} />}
          </button>
        </div>
      </header>

      {(bannerError || audioError) && (
        <div className="error-banner" role="alert">
          <span>
            {audioError ? `[${audioError.source}] ${audioError.code}: ${audioError.message}` : bannerError}
          </span>
          <div className="row">
            {audioError?.code === 'PERMISSION_DENIED' && window.copilotAPI?.audio && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() =>
                  void window.copilotAPI?.audio.openPrivacySettings(
                    audioError.source === 'microphone' ? 'mic' : 'system'
                  )
                }
              >
                Open macOS Privacy Settings
              </button>
            )}
            <button type="button" className="icon-btn" onClick={clearError} aria-label="Dismiss error">
              <X size={13} />
            </button>
          </div>
        </div>
      )}

      {compactMode && (
        <nav className="compact-nav" aria-label="Compact Navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`btn btn-sm ${activeTab === item.id ? 'btn-primary' : ''}`}
              onClick={() => setActiveTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      )}

      <div className="app-body">
        {!compactMode && (
          <aside className="sidebar" aria-label="Main Navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(item.id)}
                >
                  <Icon size={15} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </aside>
        )}

        <main className="main-content">
          {activeTab === 'dashboard' && <DashboardView />}
          {activeTab === 'interview' && <InterviewWorkspace />}
          {activeTab === 'knowledge' && <KnowledgeBaseView />}
          {activeTab === 'history' && <HistoryView />}
          {activeTab === 'analytics' && <AnalyticsView />}
          {activeTab === 'settings' && <SettingsView />}
        </main>
      </div>

      <ConsentModal />
    </div>
  );
}
export default App;

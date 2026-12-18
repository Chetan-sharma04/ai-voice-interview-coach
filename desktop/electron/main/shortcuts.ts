import { BrowserWindow, globalShortcut } from 'electron';
import { WindowManager } from './window-manager';

export interface ShortcutConfig {
  toggle_compact: string;
  toggle_always_on_top: string;
  toggle_pause_resume: string;
  toggle_visibility: string;
}

export const DEFAULT_SHORTCUTS: ShortcutConfig = {
  toggle_compact: 'CommandOrControl+Shift+Space',
  toggle_always_on_top: 'CommandOrControl+Shift+A',
  toggle_pause_resume: 'CommandOrControl+Shift+R',
  toggle_visibility: 'CommandOrControl+Shift+H',
};

export class ShortcutManager {
  private current: ShortcutConfig = { ...DEFAULT_SHORTCUTS };
  private windowManager: WindowManager;

  constructor(windowManager: WindowManager) {
    this.windowManager = windowManager;
  }

  getConfig(): ShortcutConfig {
    return { ...this.current };
  }

  registerAll(config?: Partial<ShortcutConfig>): { registered: ShortcutConfig; warnings: string[] } {
    this.unregisterAll();
    this.current = { ...this.current, ...(config || {}) };
    const warnings: string[] = [];

    const bind = (accelerator: string, handler: () => void, label: string) => {
      if (!accelerator) return;
      try {
        const ok = globalShortcut.register(accelerator, handler);
        if (!ok) {
          warnings.push(`Shortcut '${accelerator}' (${label}) is already claimed by another app.`);
        }
      } catch (err) {
        warnings.push(`Invalid shortcut '${accelerator}' (${label}): ${String(err)}`);
      }
    };

    bind(
      this.current.toggle_compact,
      () => {
        const s = this.windowManager.getState();
        this.windowManager.setCompactMode(!s.compactMode);
      },
      'toggle_compact'
    );

    bind(
      this.current.toggle_always_on_top,
      () => {
        const s = this.windowManager.getState();
        this.windowManager.setAlwaysOnTop(!s.alwaysOnTop);
      },
      'toggle_always_on_top'
    );

    bind(
      this.current.toggle_visibility,
      () => {
        this.windowManager.toggleVisibility();
      },
      'toggle_visibility'
    );

    bind(
      this.current.toggle_pause_resume,
      () => {
        const win: BrowserWindow | null = this.windowManager.getWindow();
        win?.webContents.send('shortcut:triggered', { action: 'toggle_pause_resume' });
      },
      'toggle_pause_resume'
    );

    return { registered: this.getConfig(), warnings };
  }

  unregisterAll(): void {
    globalShortcut.unregisterAll();
  }
}

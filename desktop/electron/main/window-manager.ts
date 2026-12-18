import { BrowserWindow, Rectangle, screen } from 'electron';
import path from 'path';

export interface WindowState {
  alwaysOnTop: boolean;
  opacity: number;
  compactMode: boolean;
  visible: boolean;
}

const COMPACT_SIZE = { width: 470, height: 690 };
const EXPANDED_SIZE = { width: 1280, height: 840 };

export class WindowManager {
  private win: BrowserWindow | null = null;
  private expandedBounds: Rectangle | null = null;
  private state: WindowState = {
    alwaysOnTop: true,
    opacity: 0.94,
    compactMode: false,
    visible: true,
  };

  createMainWindow(): BrowserWindow {
    const primary = screen.getPrimaryDisplay().workAreaSize;
    const width = Math.min(EXPANDED_SIZE.width, primary.width - 60);
    const height = Math.min(EXPANDED_SIZE.height, primary.height - 60);

    const win = new BrowserWindow({
      width,
      height,
      minWidth: 380,
      minHeight: 520,
      x: Math.max(24, Math.round((primary.width - width) / 2)),
      y: Math.max(24, Math.round((primary.height - height) / 2)),
      show: false,
      resizable: true,
      maximizable: true,
      minimizable: true,
      movable: true,
      transparent: true,
      backgroundColor: '#00000000',
      vibrancy: 'under-window',
      visualEffectState: 'active',
      titleBarStyle: 'hiddenInset',
      trafficLightPosition: { x: 16, y: 16 },
      alwaysOnTop: this.state.alwaysOnTop,
      webPreferences: {
        preload: path.join(__dirname, '../preload/index.js'),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
        webSecurity: true,
        allowRunningInsecureContent: false,
      },
    });

    // Policy: NEVER enable screen-capture exclusion, stealth, or proctoring bypass.
    win.setContentProtection(false);
    win.setOpacity(this.state.opacity);
    if (this.state.alwaysOnTop) {
      win.setAlwaysOnTop(true, 'floating');
    }

    // Security: block external navigation and popup windows inside the app shell.
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    win.webContents.on('will-navigate', (event, targetUrl) => {
      const allowed =
        targetUrl.startsWith('http://127.0.0.1:5173') ||
        targetUrl.startsWith('http://localhost:5173') ||
        targetUrl.startsWith('file://');
      if (!allowed) {
        event.preventDefault();
      }
    });

    win.once('ready-to-show', () => {
      win.show();
    });

    win.on('closed', () => {
      this.win = null;
    });

    this.win = win;
    return win;
  }

  getWindow(): BrowserWindow | null {
    return this.win;
  }

  getState(): WindowState {
    return { ...this.state };
  }

  setOpacity(value: number): WindowState {
    const clamped = Math.max(0.35, Math.min(1.0, Number(value) || 0.94));
    this.state.opacity = clamped;
    this.win?.setOpacity(clamped);
    this.emitState();
    return this.getState();
  }

  setAlwaysOnTop(flag: boolean): WindowState {
    this.state.alwaysOnTop = Boolean(flag);
    if (this.win) {
      this.win.setAlwaysOnTop(this.state.alwaysOnTop, 'floating');
    }
    this.emitState();
    return this.getState();
  }

  setCompactMode(compact: boolean): WindowState {
    if (!this.win) {
      this.state.compactMode = compact;
      return this.getState();
    }
    const currentlyCompact = this.state.compactMode;
    if (compact && !currentlyCompact) {
      this.expandedBounds = this.win.getBounds();
      const display = screen.getDisplayMatching(this.expandedBounds).workArea;
      const targetX = Math.max(display.x + 16, display.x + display.width - COMPACT_SIZE.width - 24);
      const targetY = Math.max(display.y + 16, display.y + 32);
      this.win.setBounds(
        {
          x: targetX,
          y: targetY,
          width: COMPACT_SIZE.width,
          height: Math.min(COMPACT_SIZE.height, display.height - 48),
        },
        true
      );
    } else if (!compact && currentlyCompact) {
      const target = this.expandedBounds ?? {
        x: 100,
        y: 80,
        width: EXPANDED_SIZE.width,
        height: EXPANDED_SIZE.height,
      };
      this.win.setBounds(target, true);
    }
    this.state.compactMode = compact;
    this.emitState();
    return this.getState();
  }

  toggleVisibility(): WindowState {
    if (!this.win) return this.getState();
    if (this.win.isVisible()) {
      this.win.hide();
      this.state.visible = false;
    } else {
      this.win.show();
      this.win.focus();
      this.state.visible = true;
    }
    this.emitState();
    return this.getState();
  }

  private emitState(): void {
    this.win?.webContents.send('window:state-changed', this.getState());
  }
}

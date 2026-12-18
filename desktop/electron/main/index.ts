import { ChildProcess, spawn } from 'child_process';
import { app, BrowserWindow } from 'electron';
import fs from 'fs';
import http from 'http';
import path from 'path';
import { registerIpcHandlers } from '../ipc/handlers';
import { AudioManager } from './audio-manager';
import { ShortcutManager } from './shortcuts';
import { WindowManager } from './window-manager';

let backendProc: ChildProcess | null = null;
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
const windowManager = new WindowManager();
const audioManager = new AudioManager(() => windowManager.getWindow());
const shortcutManager = new ShortcutManager(windowManager);

function checkBackendReachable(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get('http://127.0.0.1:8765/api/health', { timeout: 1200 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function ensureBackendRunning(): Promise<void> {
  const alive = await checkBackendReachable();
  if (alive) return;

  const repoBackendDir = path.resolve(__dirname, '../../../backend');
  const pythonBin = path.join(repoBackendDir, '.venv/bin/python');
  if (!fs.existsSync(pythonBin)) {
    return;
  }

  backendProc = spawn(
    pythonBin,
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8765'],
    {
      cwd: repoBackendDir,
      stdio: 'ignore',
    }
  );
  backendProc.on('exit', () => {
    backendProc = null;
  });

  for (let i = 0; i < 20; i++) {
    if (await checkBackendReachable()) break;
    await new Promise((r) => setTimeout(r, 300));
  }
}

async function createApp(): Promise<void> {
  await ensureBackendRunning();

  const win = windowManager.createMainWindow();
  registerIpcHandlers(windowManager, audioManager, shortcutManager);
  shortcutManager.registerAll();

  const devUrl = process.env.VITE_DEV_SERVER_URL || 'http://127.0.0.1:5173';
  const distHtml = path.join(__dirname, '../../dist/index.html');

  if (!app.isPackaged && process.env.NODE_ENV !== 'production') {
    try {
      await win.loadURL(devUrl);
    } catch {
      if (fs.existsSync(distHtml)) {
        await win.loadFile(distHtml);
      }
    }
  } else if (fs.existsSync(distHtml)) {
    await win.loadFile(distHtml);
  }
}

app.whenReady().then(() => {
  void createApp();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      void createApp();
    }
  });
});

app.on('will-quit', () => {
  shortcutManager.unregisterAll();
  audioManager.stopAll();
  if (backendProc && !backendProc.killed) {
    backendProc.kill('SIGTERM');
    backendProc = null;
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

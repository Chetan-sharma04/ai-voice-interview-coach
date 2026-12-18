import { desktopCapturer, dialog, ipcMain, shell } from 'electron';
import fs from 'fs';
import path from 'path';
import { AudioManager, AudioSourceKind } from '../main/audio-manager';
import { ShortcutConfig, ShortcutManager } from '../main/shortcuts';
import { WindowManager } from '../main/window-manager';

export function registerIpcHandlers(
  windowManager: WindowManager,
  audioManager: AudioManager,
  shortcutManager: ShortcutManager
): void {
  ipcMain.handle('window:get-state', () => windowManager.getState());
  ipcMain.handle('window:set-opacity', (_ev, opacity: number) => windowManager.setOpacity(opacity));
  ipcMain.handle('window:set-always-on-top', (_ev, flag: boolean) =>
    windowManager.setAlwaysOnTop(flag)
  );
  ipcMain.handle('window:set-compact', (_ev, compact: boolean) =>
    windowManager.setCompactMode(compact)
  );
  ipcMain.handle('window:toggle-visibility', () => windowManager.toggleVisibility());

  ipcMain.handle('audio:get-permissions', () => audioManager.getPermissions());
  ipcMain.handle('audio:request-permission', (_ev, kind: 'mic' | 'system') =>
    audioManager.requestPermission(kind)
  );
  ipcMain.handle('audio:list-devices', () => audioManager.listDevices());
  ipcMain.handle(
    'audio:start-capture',
    (_ev, params: { source: AudioSourceKind; deviceId?: string | null }) =>
      audioManager.startCapture(params.source, params.deviceId)
  );
  ipcMain.handle('audio:stop-capture', (_ev, source?: AudioSourceKind) => {
    audioManager.stopCapture(source);
    return { stopped: true };
  });
  ipcMain.handle('audio:open-privacy-settings', async (_ev, kind: 'mic' | 'system' = 'system') => {
    const target =
      kind === 'mic'
        ? 'x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone'
        : 'x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture';
    await shell.openExternal(target);
    return { opened: true };
  });

  ipcMain.handle('shortcuts:get', () => shortcutManager.getConfig());
  ipcMain.handle('shortcuts:update', (_ev, cfg: Partial<ShortcutConfig>) =>
    shortcutManager.registerAll(cfg)
  );

  ipcMain.handle('screen:capture', async () => {
    const win = windowManager.getWindow();
    const wasVisible = Boolean(win && win.isVisible());
    try {
      if (win && wasVisible) {
        win.hide();
        await new Promise((r) => setTimeout(r, 150));
      }
      const sources = await desktopCapturer.getSources({
        types: ['screen'],
        thumbnailSize: { width: 1920, height: 1080 },
      });
      if (win && wasVisible) {
        win.showInactive();
      }
      const primary = sources[0];
      if (!primary || primary.thumbnail.isEmpty()) {
        // Trigger macOS permission prompt registration if not yet authorized
        await audioManager.requestPermission('system');
        return {
          ok: false,
          error:
            'Screen Recording permission is not active for this build. In System Settings -> Screen & System Audio Recording, remove (-) any older Interview Copilot entry, re-add (+) Interview Copilot.app, toggle ON, and restart.',
        };
      }
      return {
        ok: true,
        imageBase64: primary.thumbnail.toPNG().toString('base64'),
      };
    } catch (err) {
      if (win && wasVisible && !win.isVisible()) {
        win.showInactive();
      }
      await audioManager.requestPermission('system').catch(() => undefined);
      const rawMsg = err instanceof Error ? err.message : String(err);
      return {
        ok: false,
        error: `Screen Recording permission required (${rawMsg}). Open System Settings -> Screen & System Audio Recording, remove (-) and re-add (+) Interview Copilot.app, enable it, and restart.`,
      };
    }
  });

  ipcMain.handle('dialog:pick-knowledge-file', async () => {
    const win = windowManager.getWindow();
    const res = await dialog.showOpenDialog(win ?? undefined!, {
      properties: ['openFile'],
      filters: [
        { name: 'Documents', extensions: ['pdf', 'docx', 'md', 'txt'] },
      ],
    });
    if (res.canceled || res.filePaths.length === 0) {
      return null;
    }
    const filePath = res.filePaths[0];
    const bytes = fs.readFileSync(filePath);
    return {
      filename: path.basename(filePath),
      base64: bytes.toString('base64'),
    };
  });
}

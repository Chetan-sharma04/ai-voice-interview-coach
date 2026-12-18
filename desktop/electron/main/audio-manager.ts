import { ChildProcess, execFile, spawn } from 'child_process';
import { app, BrowserWindow } from 'electron';
import fs from 'fs';
import path from 'path';
import readline from 'readline';
import { promisify } from 'util';

const execFileAsync = promisify(execFile);

export interface MacPermissionStatus {
  microphone: 'authorized' | 'denied' | 'restricted' | 'not_determined' | 'unknown';
  system_audio: 'authorized' | 'denied' | 'not_determined' | 'unsupported' | 'unknown';
  core_audio_tap_supported: boolean;
  macos_version: string;
  helper_available: boolean;
  error?: string;
}

export interface AudioDeviceInfo {
  id: string;
  name: string;
  kind: 'microphone' | 'system_audio' | 'output';
  channels: number;
  sample_rate: number;
  is_default: boolean;
  available: boolean;
}

export type AudioSourceKind = 'microphone' | 'system_audio';

export class AudioManager {
  private processes = new Map<AudioSourceKind, ChildProcess>();
  private getWindow: () => BrowserWindow | null;
  private frameQueueCount = new Map<AudioSourceKind, number>();
  private readonly maxQueuedFrames = 64;

  constructor(getWindow: () => BrowserWindow | null) {
    this.getWindow = getWindow;
  }

  resolveHelperPath(): string | null {
    const candidates = [
      path.join(process.resourcesPath || '', 'native/InterviewCopilotAudioHelper.app/Contents/MacOS/macos-audio-helper'),
      path.join(__dirname, '../../electron/native/InterviewCopilotAudioHelper.app/Contents/MacOS/macos-audio-helper'),
      path.join(app.getAppPath(), 'electron/native/InterviewCopilotAudioHelper.app/Contents/MacOS/macos-audio-helper'),
      path.join(__dirname, '../../electron/native/macos-audio-helper'),
      path.join(app.getAppPath(), 'electron/native/macos-audio-helper'),
    ];
    for (const candidate of candidates) {
      if (candidate && fs.existsSync(candidate)) {
        return candidate;
      }
    }
    return null;
  }

  async getPermissions(): Promise<MacPermissionStatus> {
    const helper = this.resolveHelperPath();
    if (!helper) {
      return {
        microphone: 'unknown',
        system_audio: 'unknown',
        core_audio_tap_supported: false,
        macos_version: process.platform === 'darwin' ? 'macOS' : process.platform,
        helper_available: false,
        error: 'Native macos-audio-helper binary not built. Run npm run build:native in desktop/.',
      };
    }
    try {
      const { stdout } = await execFileAsync(helper, ['permissions'], { timeout: 5000 });
      const parsed = JSON.parse(stdout.trim());
      return { ...parsed, helper_available: true };
    } catch (err) {
      return {
        microphone: 'unknown',
        system_audio: 'unknown',
        core_audio_tap_supported: false,
        macos_version: 'macOS',
        helper_available: false,
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  async requestPermission(kind: 'mic' | 'system'): Promise<Record<string, unknown>> {
    const helper = this.resolveHelperPath();
    if (!helper) {
      return {
        granted: false,
        status: 'unavailable',
        error: 'Native macos-audio-helper binary not found.',
      };
    }
    try {
      const { stdout } = await execFileAsync(helper, ['request-permission', kind], {
        timeout: 30000,
      });
      return JSON.parse(stdout.trim());
    } catch (err) {
      return {
        granted: false,
        status: 'error',
        error: err instanceof Error ? err.message : String(err),
      };
    }
  }

  async listDevices(): Promise<AudioDeviceInfo[]> {
    const helper = this.resolveHelperPath();
    if (!helper) {
      return [];
    }
    try {
      const { stdout } = await execFileAsync(helper, ['devices'], { timeout: 5000 });
      const parsed = JSON.parse(stdout.trim());
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  startCapture(source: AudioSourceKind, deviceId?: string | null): { started: boolean; error?: string } {
    this.stopCapture(source);
    const helper = this.resolveHelperPath();
    if (!helper) {
      const msg = 'Native macos-audio-helper binary is missing. Run npm run build:native.';
      this.sendToRenderer('audio:error', {
        source,
        code: 'HELPER_MISSING',
        message: msg,
        recoverable: true,
      });
      return { started: false, error: msg };
    }

    const args = ['capture', '--source', source];
    if (deviceId) {
      args.push('--device', deviceId);
    }

    const child = spawn(helper, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    this.processes.set(source, child);
    this.frameQueueCount.set(source, 0);

    if (child.stdout) {
      const rl = readline.createInterface({ input: child.stdout });
      rl.on('line', (line) => {
        const trimmed = line.trim();
        if (!trimmed) return;
        try {
          const msg = JSON.parse(trimmed);
          if (msg.type === 'audio') {
            const queued = this.frameQueueCount.get(source) ?? 0;
            if (queued >= this.maxQueuedFrames) {
              return; // Enforce strict bounded in-memory queue
            }
            this.frameQueueCount.set(source, queued + 1);
            this.sendToRenderer('audio:frame', msg);
            this.frameQueueCount.set(source, Math.max(0, (this.frameQueueCount.get(source) ?? 1) - 1));
          } else if (msg.type === 'error') {
            this.sendToRenderer('audio:error', msg);
          } else if (msg.type === 'ready') {
            this.sendToRenderer('audio:capture-ready', msg);
          }
        } catch {
          // Ignore malformed stdout lines
        }
      });
    }

    child.stderr?.on('data', (buf: Buffer) => {
      const errText = buf.toString('utf8').trim();
      if (errText) {
        this.sendToRenderer('audio:error', {
          source,
          code: 'HELPER_STDERR',
          message: errText,
          recoverable: true,
        });
      }
    });

    child.on('exit', (code) => {
      if (this.processes.get(source) === child) {
        this.processes.delete(source);
        this.frameQueueCount.delete(source);
        if (code !== null && code !== 0 && code !== 15) {
          this.sendToRenderer('audio:capture-stopped', { source, exitCode: code });
        }
      }
    });

    return { started: true };
  }

  stopCapture(source?: AudioSourceKind): void {
    const targets: AudioSourceKind[] = source ? [source] : ['microphone', 'system_audio'];
    for (const src of targets) {
      const proc = this.processes.get(src);
      if (proc && !proc.killed) {
        proc.kill('SIGTERM');
      }
      this.processes.delete(src);
      this.frameQueueCount.delete(src);
    }
  }

  stopAll(): void {
    this.stopCapture();
  }

  private sendToRenderer(channel: string, payload: unknown): void {
    const win = this.getWindow();
    if (win && !win.isDestroyed()) {
      win.webContents.send(channel, payload);
    }
  }
}

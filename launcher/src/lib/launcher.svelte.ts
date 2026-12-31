// SPDX-License-Identifier: AGPL-3.0-or-later
// What the launcher knows and does. The components only show it.
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';
import { open } from '@tauri-apps/plugin-dialog';
import type {
  AppSnapshot,
  DisplayMode,
  FoundVersion,
  GameId,
  LaunchFinished,
  ScanFinished,
  SetupFinished,
  SetupProgress,
  VersionDefinition
} from '../types';

export type Tone = 'neutral' | 'success' | 'error';
/** What the game's main button does next, from an empty launcher to a game that runs. */
export type Step = 'not-playable' | 'running' | 'setting-up' | 'choose-discs' | 'scanning' | 'no-disc' | 'set-up' | 'choose-program' | 'play';

class Launcher {
  snapshot = $state<AppSnapshot | null>(null);
  page = $state<'games' | 'settings'>('games');
  selectedGame = $state<GameId>('sly2');
  selectedVersions = $state<Partial<Record<GameId, string>>>({});
  found = $state<FoundVersion[]>([]);
  scanning = $state(false);
  scanErrors = $state<string[]>([]);
  settingUp = $state('');
  running = $state<GameId | null>(null);
  movingData = $state(false);
  message = $state<{ text: string; tone: Tone } | null>(null);

  versionsOf(game: GameId): VersionDefinition[] {
    const versions = this.snapshot?.versions.filter((version) => version.game_id === game) ?? [];
    return [...versions].sort((first, second) => Number(this.runs(game, second.id)) - Number(this.runs(game, first.id)));
  }

  /** The version picked for the game, or the first one that the native port runs. */
  versionOf(game: GameId): VersionDefinition | undefined {
    const versions = this.versionsOf(game);
    return versions.find((version) => version.id === this.selectedVersions[game]) ?? versions[0];
  }

  runs(game: GameId, version: string): boolean {
    return this.snapshot?.port_versions.includes(`${game}:${version}`) ?? false;
  }

  isPlayable(game: GameId): boolean {
    return this.snapshot?.port_versions.some((version) => version.startsWith(`${game}:`)) ?? false;
  }

  isSetUp(game: GameId, version: string): boolean {
    return this.snapshot?.installed_versions.includes(`${game}:${version}`) ?? false;
  }

  imageOf(game: GameId, version: string): string {
    return (
      this.found.find((item) => item.game_id === game && item.version_id === version)?.image ??
      this.snapshot?.config.installed[`${game}:${version}`]?.image ??
      ''
    );
  }

  programOf(game: GameId): string {
    return this.snapshot?.config.game_ports[game] ?? '';
  }

  displayOf(game: GameId): DisplayMode {
    return this.snapshot?.config.display_mode[game] ?? 'borderless_fullscreen';
  }

  stepOf(game: GameId): Step {
    const version = this.versionOf(game)?.id;
    if (!version || !this.runs(game, version)) return 'not-playable';
    if (this.running === game) return 'running';
    if (this.settingUp === `${game}:${version}`) return 'setting-up';
    if (!this.imageOf(game, version)) {
      if (!this.snapshot?.config.disc_folder) return 'choose-discs';
      return this.scanning ? 'scanning' : 'no-disc';
    }
    if (!this.isSetUp(game, version)) return 'set-up';
    return this.programOf(game) ? 'play' : 'choose-program';
  }

  say(text: string, tone: Tone = 'neutral') {
    this.message = { text, tone };
  }

  private async attempt(action: () => Promise<void>) {
    try {
      await action();
    } catch (error) {
      this.say(error instanceof Error ? error.message : String(error), 'error');
    }
  }

  async refresh() {
    this.snapshot = await invoke<AppSnapshot>('get_state');
  }

  /** Listens to the backend and scans the discs. Returns what stops the listening. */
  start(): () => void {
    const stops: UnlistenFn[] = [];
    let stopped = false;
    const on = async <Payload>(name: string, handle: (payload: Payload) => void) => {
      const stop = await listen<Payload>(name, (event) => handle(event.payload));
      if (stopped) stop();
      else stops.push(stop);
    };
    void this.attempt(async () => {
      await on<FoundVersion>('scan-version-found', (item) => {
        if (!this.found.some((known) => known.image === item.image && known.version_id === item.version_id)) this.found.push(item);
      });
      await on<ScanFinished>('scan-finished', (result) => {
        this.scanning = false;
        this.scanErrors = result.errors;
        if (result.found_count > 0) return;
        const failed = result.inspected === 0 && result.errors.length > 0;
        this.say(failed ? `The disc folder could not be read: ${result.errors[0]}` : 'No disc of these games was found in the folder.', failed ? 'error' : 'neutral');
      });
      await on<SetupProgress>('setup-progress', (progress) => this.say(progress.message));
      await on<SetupFinished>('setup-finished', (result) => {
        this.settingUp = '';
        this.say(result.message, result.success ? 'success' : 'error');
        void this.attempt(() => this.refresh());
      });
      await on<LaunchFinished>('launch-finished', (result) => {
        this.running = null;
        if (!result.success) this.say(result.message, 'error');
        else this.message = null;
        void this.attempt(() => this.refresh());
      });
      await on<string>('launcher-status', (text) => this.say(text));
      await this.refresh();
      if (this.snapshot?.startup_status) this.say(this.snapshot.startup_status, 'error');
      if (this.snapshot?.config.disc_folder) await this.scan();
    });
    return () => {
      stopped = true;
      for (const stop of stops) stop();
    };
  }

  async scan() {
    this.found = [];
    this.scanErrors = [];
    this.scanning = true;
    try {
      await invoke('scan_discs');
    } catch (error) {
      this.scanning = false;
      this.say(String(error), 'error');
    }
  }

  chooseDiscFolder() {
    return this.attempt(async () => {
      const folder = await open({ directory: true, multiple: false, defaultPath: this.snapshot?.config.disc_folder ?? undefined });
      if (typeof folder !== 'string') return;
      await invoke('save_disc_folder', { path: folder });
      await this.refresh();
      await this.scan();
    });
  }

  chooseProgram(game: GameId) {
    return this.attempt(async () => {
      const path = await open({ directory: false, multiple: false });
      if (typeof path !== 'string') return;
      await invoke('set_game_port', { gameId: game, path });
      await this.refresh();
    });
  }

  setDisplay(game: GameId, mode: DisplayMode) {
    return this.attempt(async () => {
      await invoke('set_display_mode', { gameId: game, mode });
      await this.refresh();
    });
  }

  openSaves(game: GameId) {
    return this.attempt(() => invoke('open_saves_folder', { gameId: game }));
  }

  moveData() {
    return this.attempt(async () => {
      const folder = await open({ directory: true, multiple: false });
      if (typeof folder !== 'string') return;
      this.movingData = true;
      this.say('Copying and checking the data…');
      try {
        this.say(await invoke<string>('move_data_directory', { path: folder }), 'success');
        await this.refresh();
      } finally {
        this.movingData = false;
      }
    });
  }

  async setUp(game: GameId, version: string) {
    this.settingUp = `${game}:${version}`;
    try {
      await invoke('setup_version', { gameId: game, versionId: version, image: this.imageOf(game, version) });
    } catch (error) {
      this.settingUp = '';
      this.say(String(error), 'error');
    }
  }

  async play(game: GameId, version: string) {
    this.running = game;
    this.message = null;
    try {
      await invoke('launch_game', { gameId: game, versionId: version, image: this.imageOf(game, version) });
    } catch (error) {
      this.running = null;
      this.say(String(error), 'error');
    }
  }

  /** The main button. */
  async advance(game: GameId) {
    const version = this.versionOf(game)?.id;
    if (!version) return;
    const step = this.stepOf(game);
    if (step === 'choose-discs' || step === 'no-disc') await this.chooseDiscFolder();
    else if (step === 'set-up') await this.setUp(game, version);
    else if (step === 'choose-program') await this.chooseProgram(game);
    else if (step === 'play') await this.play(game, version);
  }
}

export const launcher = new Launcher();

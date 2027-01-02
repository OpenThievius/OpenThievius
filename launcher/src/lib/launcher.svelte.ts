// SPDX-License-Identifier: AGPL-3.0-or-later
// What the launcher knows and does. The components only show it.
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { open } from '@tauri-apps/plugin-dialog';

import type {
  AppSnapshot,
  BuildFinished,
  BuildProgress,
  Change,
  DisplayMode,
  FoundVersion,
  GameId,
  LaunchFinished,
  Mod,
  ModOffer,
  Preferences,
  ScanFinished,
  SetupFinished,
  SetupProgress,
  UpdateChannel,
  UpdateOffer,
  UpdateProgress,
  VersionDefinition
} from '../types';
import { controller } from './controller.svelte';

export type Tone = 'neutral' | 'success' | 'error';

/** What the game's main button does next, from an empty launcher to a game that runs. */
export type Step =
  | 'not-playable'
  | 'running'
  | 'building'
  | 'setting-up'
  | 'scanning'
  | 'choose-disc'
  | 'build'
  | 'play';

export type Page = 'games' | 'mods' | 'settings';

export interface Build {
  game: GameId;
  step: string;
  percent: number | null;
  lines: string[];
}

export interface PickRequest {
  title: string;
  /** Whether a folder is picked, and not a file. */
  directory?: boolean;
  /** The only files to show. */
  extensions?: string[];
  /** The folder to begin in. */
  start?: string;
}

const KEPT_LINES = 200;

class Launcher {
  snapshot = $state<AppSnapshot | null>(null);
  page = $state<Page>('games');
  selectedGame = $state<GameId>('sly2');
  selectedVersions = $state<Partial<Record<GameId, string>>>({});
  found = $state<FoundVersion[]>([]);
  scanning = $state(false);
  scanErrors = $state<string[]>([]);
  settingUp = $state('');
  build = $state<Build | null>(null);
  running = $state<GameId | null>(null);
  movingData = $state(false);
  private fromShortcut = false;
  message = $state<{ text: string; tone: Tone } | null>(null);
  /** The release of the launcher that can be installed. */
  update = $state<UpdateOffer | null>(null);
  updateShown = $state(false);
  checkingUpdate = $state(false);
  updating = $state<UpdateProgress | null>(null);
  updateError = $state('');
  /** The mods that can be downloaded, for the games that were asked about. */
  offers = $state<Partial<Record<GameId, ModOffer[]>>>({});
  lookingForMods = $state(false);
  /** Why the mods that can be downloaded are not known. */
  offersError = $state('');
  /** The mod that is being downloaded. */
  installing = $state('');
  /** What is asked for in the launcher's own file picker. */
  picking = $state<PickRequest | null>(null);
  private pickEnded?: (path: string | null) => void;
  private setupEnded?: (success: boolean) => void;
  private buildEnded?: (success: boolean) => void;

  versionsOf(game: GameId): VersionDefinition[] {
    const versions = this.snapshot?.versions.filter((version) => version.game_id === game) ?? [];

    return [...versions].sort(
      (first, second) => Number(this.runs(game, second.id)) - Number(this.runs(game, first.id))
    );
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
    const setUp = this.snapshot?.config.installed[`${game}:${version}`]?.image;

    if (setUp) return setUp;

    return (
      this.found.find((item) => item.game_id === game && item.version_id === version)?.image ?? ''
    );
  }

  programOf(game: GameId): string {
    return this.snapshot?.programs[game] ?? '';
  }

  /** Whether the game is played with a program the user picked, which updates of the launcher do not change. */
  isChosen(game: GameId): boolean {
    const chosen = this.snapshot?.config.game_ports[game];

    return !!chosen && chosen === this.programOf(game);
  }

  /** Whether the game's program came with the launcher, which then compiles nothing. */
  isIncluded(game: GameId): boolean {
    return this.snapshot?.included.includes(game) ?? false;
  }

  isModdable(game: GameId): boolean {
    return !!this.snapshot?.mods[game];
  }

  modsOf(game: GameId): Mod[] {
    return this.snapshot?.mods[game] ?? [];
  }

  /** The newer version of a mod that can be downloaded. */
  updateOf(game: GameId, name: string): ModOffer | undefined {
    return this.offers[game]?.find((offer) => offer.id === name && offer.update && !offer.problem);
  }

  /** Whether a mod of any game has a newer version. */
  hasModUpdates(): boolean {
    return Object.values(this.offers).some((offers) =>
      offers.some((offer) => offer.update && !offer.problem)
    );
  }

  changesOf(game: GameId): Change[] {
    return this.snapshot?.changes[game] ?? [];
  }

  get preferences(): Preferences | undefined {
    return this.snapshot?.config.preferences;
  }

  savePreferences(change: Partial<Preferences>) {
    return this.attempt(async () => {
      if (!this.preferences) return;
      await invoke('set_preferences', { preferences: { ...this.preferences, ...change } });
      await this.refresh();
    });
  }

  createShortcut(game: GameId) {
    return this.attempt(async () => {
      const path = await invoke<string>('create_shortcut', { gameId: game });

      this.say(`Shortcut written to ${path}.`, 'success');
    });
  }

  /** A start from a shortcut (--play): the game without the launcher's window, which then closes. */
  private async playShortcut() {
    const game = await invoke<GameId | null>('take_play_request');

    if (!game) return;
    this.selectedGame = game;
    // Anything left to set up or compile is shown, not done unseen.
    if (this.stepOf(game) !== 'play') return;
    this.fromShortcut = true;
    await getCurrentWindow().hide();
    await this.advance(game);
    if (this.running !== game) await this.showAfterShortcut();
  }

  private async showAfterShortcut() {
    this.fromShortcut = false;
    await getCurrentWindow().show();
  }

  playsWithMods(game: GameId): boolean {
    return this.snapshot?.config.mods[game]?.enabled ?? true;
  }

  displayOf(game: GameId): DisplayMode {
    return this.snapshot?.config.display_mode[game] ?? 'borderless_fullscreen';
  }

  /** Times the console's resolution, or null when the game chooses for its window. */
  resolutionOf(game: GameId): number | null {
    return this.snapshot?.config.resolution[game] ?? null;
  }

  stepOf(game: GameId): Step {
    const version = this.versionOf(game)?.id;

    if (!version || !this.runs(game, version)) return 'not-playable';
    if (this.running === game) return 'running';
    if (this.build?.game === game) return 'building';
    if (this.settingUp === `${game}:${version}`) return 'setting-up';
    if (!this.imageOf(game, version)) return this.scanning ? 'scanning' : 'choose-disc';

    return this.programOf(game) ? 'play' : 'build';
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

  /** The back button, when no menu or dialog is open. */
  goBack() {
    if (this.message) {
      this.message = null;
    } else if (this.page !== 'games') {
      controller.startAfresh();
      this.page = 'games';
    }
  }

  /** Asks for a file or a folder: in the system's window, or in the launcher's own where there is no mouse. */
  private pick(request: PickRequest): Promise<string | null> {
    const { title, directory = false, extensions, start } = request;

    if (!controller.family && !this.snapshot?.handheld)
      return open({
        title,
        directory,
        multiple: false,
        defaultPath: start,
        filters: extensions && [{ name: 'Disc image', extensions }]
      });
    this.picking = request;

    return new Promise((resolve) => (this.pickEnded = resolve));
  }

  picked(path: string | null) {
    this.picking = null;
    this.pickEnded?.(path);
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
        if (
          !this.found.some(
            (known) => known.image === item.image && known.version_id === item.version_id
          )
        )
          this.found.push(item);
      });
      await on<ScanFinished>('scan-finished', (result) => {
        this.scanning = false;
        this.scanErrors = result.errors;
        if (result.found_count > 0) return;
        const failed = result.inspected === 0 && result.errors.length > 0;

        this.say(
          failed
            ? `The disc folder could not be read: ${result.errors[0]}`
            : 'No disc of these games was found in the folder.',
          failed ? 'error' : 'neutral'
        );
      });
      await on<SetupProgress>('setup-progress', (progress) => this.say(progress.message));
      await on<SetupFinished>('setup-finished', (result) => {
        this.settingUp = '';
        if (!result.success) this.say(result.message, 'error');
        void this.attempt(() => this.refresh()).then(() => this.setupEnded?.(result.success));
      });
      await on<BuildProgress>('build-progress', ({ step, percent, line }) => {
        if (!this.build) return;
        if (step !== null) Object.assign(this.build, { step, percent: null });
        if (percent !== null) this.build.percent = percent;
        if (line) this.build.lines = [...this.build.lines, line].slice(-KEPT_LINES);
      });
      await on<BuildFinished>('build-finished', (result) => {
        this.build = null;
        this.say(result.message, result.success ? 'success' : result.stopped ? 'neutral' : 'error');
        void this.attempt(() => this.refresh()).then(() => this.buildEnded?.(result.success));
      });
      await on<LaunchFinished>('launch-finished', (result) => {
        this.running = null;

        if (this.fromShortcut) {
          if (result.success) void getCurrentWindow().close();
          else void this.showAfterShortcut();
        }

        if (!result.success) this.say(result.message, 'error');
        else this.message = null;
        void this.attempt(() => this.refresh());
      });
      await on<string>('launcher-status', (text) => this.say(text));
      await on<UpdateProgress>('update-progress', (progress) => {
        if (this.updating) this.updating = progress;
      });
      await this.refresh();
      if (this.snapshot?.handheld) controller.use('xbox');
      if (this.preferences?.check_updates && this.snapshot?.self_updates)
        void this.checkUpdate(false);
      if (this.preferences?.check_mod_updates)
        for (const game of Object.keys(this.snapshot?.mods ?? {}))
          void this.lookForMods(game as GameId);
      await this.playShortcut();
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

  /** Looks for a newer launcher. At the start it says nothing when there is none, or no network. */
  async checkUpdate(asked = true) {
    if (!this.snapshot?.update_channel || this.checkingUpdate) return;
    this.checkingUpdate = true;

    try {
      this.update = await invoke<UpdateOffer | null>('check_update');
      if (this.update && (asked || (this.update.ask && !this.running))) this.showUpdate();
      else if (!this.update && asked) this.say('This is the newest launcher.', 'success');
    } catch (error) {
      this.update = null;
      if (asked) this.say(String(error), 'error');
      else console.warn(error);
    } finally {
      this.checkingUpdate = false;
    }
  }

  setUpdateChannel(channel: UpdateChannel) {
    return this.attempt(async () => {
      await invoke('set_update_channel', { channel });
      await this.refresh();
      await this.checkUpdate();
    });
  }

  showUpdate() {
    this.updateError = '';
    this.updateShown = true;
  }

  putOffUpdate() {
    this.updateShown = false;

    return this.attempt(() => invoke('put_off_update', { version: this.update?.version }));
  }

  /** Ends with a new launcher in this one's place, unless it fails. */
  async installUpdate() {
    this.updateError = '';
    this.updating = { downloaded: 0, total: null };

    try {
      await invoke('install_update');
    } catch (error) {
      this.updateError = String(error);
      this.updating = null;
    }
  }

  chooseDiscFolder() {
    return this.attempt(async () => {
      const folder = await this.pick({
        title: 'Folder of your disc images',
        directory: true,
        start: this.snapshot?.config.disc_folder ?? undefined
      });

      if (typeof folder !== 'string') return;
      await invoke('save_disc_folder', { path: folder });
      await this.refresh();
      await this.scan();
    });
  }

  chooseProgram(game: GameId) {
    return this.attempt(async () => {
      const path = await this.pick({ title: 'Program that plays the game' });

      if (typeof path !== 'string') return;
      await invoke('set_game_port', { gameId: game, path });
      await this.refresh();
    });
  }

  useIncludedProgram(game: GameId) {
    return this.attempt(async () => {
      await invoke('forget_game_port', { gameId: game });
      await this.refresh();
    });
  }

  setDisplay(game: GameId, mode: DisplayMode) {
    return this.attempt(async () => {
      await invoke('set_display_mode', { gameId: game, mode });
      await this.refresh();
    });
  }

  setResolution(game: GameId, times: number | null) {
    return this.attempt(async () => {
      await invoke('set_resolution', { gameId: game, times });
      await this.refresh();
    });
  }

  openLogs(game: GameId) {
    return this.attempt(() => invoke('open_logs_folder', { gameId: game }));
  }

  openSaves(game: GameId) {
    return this.attempt(() => invoke('open_saves_folder', { gameId: game }));
  }

  moveData() {
    return this.attempt(async () => {
      const folder = await this.pick({
        title: 'Empty folder for the launcher data',
        directory: true
      });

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

  /** Checks the disc and keeps it as the game's. Tells whether that worked. */
  private setUp(game: GameId, version: string, image: string): Promise<boolean> {
    this.settingUp = `${game}:${version}`;

    return new Promise((resolve) => {
      this.setupEnded = resolve;
      invoke('setup_version', { gameId: game, versionId: version, image }).catch(
        (error: unknown) => {
          this.settingUp = '';
          this.say(String(error), 'error');
          resolve(false);
        }
      );
    });
  }

  /** Compiles the game from its disc. Tells whether that worked. */
  private compile(game: GameId, version: string): Promise<boolean> {
    this.message = null;
    this.build = { game, step: 'Starting', percent: null, lines: [] };

    return new Promise((resolve) => {
      this.buildEnded = resolve;
      invoke('build_game', { gameId: game, versionId: version }).catch((error: unknown) => {
        this.build = null;
        this.say(String(error), 'error');
        resolve(false);
      });
    });
  }

  /** Sets the disc up if it is not yet, or if it is not the one the game was set up with. */
  private async ready(game: GameId, version: string): Promise<boolean> {
    const image = this.imageOf(game, version);
    const known = this.snapshot?.config.installed[`${game}:${version}`]?.image === image;

    return (known && this.isSetUp(game, version)) || this.setUp(game, version, image);
  }

  /** Asks for a disc image, then sets its game up, and compiles it if it did not come with the launcher. */
  chooseDisc() {
    return this.attempt(async () => {
      const path = await this.pick({
        title: 'Disc image',
        extensions: ['iso', 'img', 'bin'],
        start: this.snapshot?.config.disc_folder ?? undefined
      });

      if (typeof path === 'string') await this.useDisc(path);
    });
  }

  async useDisc(path: string) {
    const disc = await invoke<FoundVersion>('identify_disc', { path });

    if (!this.runs(disc.game_id, disc.version_id))
      throw new Error(`This is ${disc.label} of a game that is not playable yet in that version.`);
    this.selectedGame = disc.game_id;
    this.selectedVersions[disc.game_id] = disc.version_id;
    if ((await this.setUp(disc.game_id, disc.version_id, path)) && !this.isIncluded(disc.game_id))
      await this.compile(disc.game_id, disc.version_id);
  }

  async rebuild(game: GameId) {
    const version = this.versionOf(game)?.id;

    if (version && (await this.ready(game, version))) await this.compile(game, version);
  }

  stopBuild() {
    return this.attempt(() => invoke('stop_build'));
  }

  addMod(game: GameId) {
    return this.attempt(async () => {
      const path = await this.pick({ title: 'Folder of the mod', directory: true });

      if (typeof path !== 'string') return;
      const name = await invoke<string>('add_mod', { gameId: game, path });

      await this.refresh();
      await this.lookForMods(game);
      this.say(`${name} was added.`, 'success');
    });
  }

  /** Asks which mods can be downloaded: the repository the first time or `again`, and else what it answered before. */
  async lookForMods(game: GameId, again = false) {
    this.lookingForMods = true;

    try {
      this.offers[game] = await invoke<ModOffer[]>('find_mods', { gameId: game, again });
      this.offersError = '';
    } catch (error) {
      this.offersError = String(error);
    } finally {
      this.lookingForMods = false;
    }
  }

  /** Puts in the newer versions of the game's mods. Without a network the game starts with those it has. */
  private async updateMods(game: GameId) {
    await this.lookForMods(game);

    for (const offer of this.offers[game] ?? [])
      if (offer.update && !offer.problem) await this.installMod(game, offer);
  }

  /** Downloads a mod, or its newer version in place of the one that is there. */
  installMod(game: GameId, offer: ModOffer) {
    if (this.installing) return;
    this.installing = offer.id;

    return this.attempt(async () => {
      try {
        const title = await invoke<string>('install_mod', { gameId: game, id: offer.id });

        await this.refresh();
        await this.lookForMods(game);
        this.say(`${title} ${offer.version} was installed.`, 'success');
      } finally {
        this.installing = '';
      }
    });
  }

  /** Switches one mod, or all of the game's together without a name. */
  switchMod(game: GameId, enabled: boolean, name: string | null = null) {
    return this.attempt(async () => {
      await invoke('switch_mod', { gameId: game, name, enabled });
      await this.refresh();
    });
  }

  createBackup(game: GameId) {
    return this.changeBackups('create_backup', { gameId: game }, 'Saves backed up.');
  }

  restoreBackup(game: GameId, name: string) {
    const done = 'Backup restored. The saves it replaced are a backup too.';

    return this.changeBackups('restore_backup', { gameId: game, name }, done);
  }

  deleteBackup(game: GameId, name: string) {
    return this.changeBackups('delete_backup', { gameId: game, name }, 'Backup deleted.');
  }

  private changeBackups(command: string, values: Record<string, string>, done: string) {
    return this.attempt(async () => {
      await invoke(command, values);
      this.say(done, 'success');
      await this.refresh();
    });
  }

  switchChange(game: GameId, key: string, on: boolean) {
    return this.attempt(async () => {
      await invoke('switch_change', { gameId: game, key, on });
      await this.refresh();
    });
  }

  removeMod(game: GameId, name: string) {
    return this.attempt(async () => {
      await invoke('remove_mod', { gameId: game, name });
      await this.refresh();
      await this.lookForMods(game);
    });
  }

  openMods(game: GameId) {
    return this.attempt(() => invoke('open_mods_folder', { gameId: game }));
  }

  async play(game: GameId, version: string) {
    this.running = game;
    this.message = null;

    try {
      await invoke('launch_game', {
        gameId: game,
        versionId: version,
        image: this.imageOf(game, version)
      });
    } catch (error) {
      this.running = null;
      this.say(String(error), 'error');
    }
  }

  /** The main button: does what is left to do, then plays. */
  async advance(game: GameId) {
    const version = this.versionOf(game)?.id;

    if (!version) return;
    const step = this.stepOf(game);

    if (step === 'building') await this.stopBuild();
    else if (step === 'choose-disc') await this.chooseDisc();
    else if (step === 'build' || step === 'play') {
      if (!(await this.ready(game, version))) return;
      if (step === 'build' && !(await this.compile(game, version))) return;
      if (this.preferences?.auto_update_mods) await this.updateMods(game);
      await this.play(game, version);
    }
  }
}

export const launcher = new Launcher();

// SPDX-License-Identifier: AGPL-3.0-or-later
export type GameId = 'sly1' | 'sly2' | 'sly3';

export type DisplayMode = 'windowed' | 'borderless_fullscreen';

export type UpdateChannel = 'stable' | 'dev';

export interface VersionDefinition {
  game_id: GameId;
  id: string;
  label: string;
  boot_name: string;
  boot_sha1: string;
}

export interface FoundVersion {
  game_id: GameId;
  version_id: string;
  label: string;
  image: string;
}

export interface InstalledVersion {
  image: string;
  executable: string;
}

export interface ModSettings {
  enabled: boolean;
  switched_off: string[];
}

export interface Mod {
  name: string;
  kind: 'textures' | 'native';
  title: string | null;
  description: string | null;
  version: string | null;
  /** Why the game left a native mod out, the last time it ran. */
  problem: string | null;
  textures: number;
  bytes: number;
  enabled: boolean;
}

/** A mod that the project publishes. */
export interface ModOffer {
  id: string;
  title: string;
  description: string | null;
  version: string;
  bytes: number;
  /** The version the player has. */
  installed: string | null;
  /** Whether this version is newer than the player's. */
  update: boolean;
  /** Why it cannot be used with this launcher. */
  problem: string | null;
}

export interface Preferences {
  theme: string;
  game_colors: boolean;
  system_title_bar: boolean;
  check_updates: boolean;
  check_mod_updates: boolean;
  auto_update_mods: boolean;
}

export type SteamState =
  'noSteam' | 'flatpakSteam' | 'noUser' | 'notAdded' | 'added' | 'outdated' | 'startedBySteam';

export interface LauncherConfig {
  preferences: Preferences;
  disc_folder: string | null;
  game_ports: Record<string, string>;
  display_mode: Record<string, DisplayMode>;
  resolution: Record<string, number>;
  installed: Record<string, InstalledVersion>;
  mods: Record<string, ModSettings>;
}

export interface Change {
  key: string;
  title: string;
  description: string;
  on: boolean;
}

export interface SavesSummary {
  bytes: number;
  modified: number | null;
}

export interface AppSnapshot {
  data_root: string;
  config: LauncherConfig;
  versions: VersionDefinition[];
  installed_versions: string[];
  port_versions: string[];
  saves: Record<string, SavesSummary>;
  logs: Record<string, { runs: number; crashed: boolean }>;
  backups: Record<string, { name: string; bytes: number }[]>;
  storage: Record<string, { label: string; bytes: number }[]>;
  programs: Record<string, string>;
  included: GameId[];
  mods: Record<string, Mod[]>;
  changes: Record<string, Change[]>;
  startup_status: string | null;
  update_channel: UpdateChannel;
  /** Only an AppImage can replace itself. */
  self_updates: boolean;
  /** Whether a controller is at hand from the start, as on a Steam Deck. */
  handheld: boolean;
}

export interface UpdateOffer {
  version: string;
  notes: string;
  /** The channel the user changed to, when the release is from there. */
  switch_to: UpdateChannel | null;
  ask: boolean;
}

export interface UpdateProgress {
  downloaded: number;
  total: number | null;
}

export interface ScanFinished {
  inspected: number;
  errors: string[];
  found_count: number;
}

export interface SetupProgress {
  game_id: GameId;
  version_id: string;
  message: string;
}

export interface SetupFinished {
  game_id: GameId;
  version_id: string;
  success: boolean;
  message: string;
  installed: InstalledVersion | null;
}

export interface BuildProgress {
  game_id: GameId;
  step: string | null;
  percent: number | null;
  line: string | null;
}

export interface BuildFinished {
  game_id: GameId;
  success: boolean;
  stopped: boolean;
  message: string;
}

export interface LaunchFinished {
  game_id: GameId;
  success: boolean;
  message: string;
}

/** A folder or a file in the launcher's own file picker. */
export interface FolderEntry {
  name: string;
  path: string;
}

export interface FolderListing {
  path: string;
  parent: string | null;
  folders: FolderEntry[];
  files: FolderEntry[];
}

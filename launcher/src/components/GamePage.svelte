<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { games } from '../lib/games';
  import { launcher, type Step } from '../lib/launcher.svelte';
  import Icon, { type IconName } from './Icon.svelte';

  type Tile = 'disc' | 'saves' | 'display' | 'program';

  let tile = $state<Tile>('disc');

  const game = $derived(games.find((entry) => entry.id === launcher.selectedGame)!);
  const versions = $derived(launcher.versionsOf(game.id));
  const version = $derived(launcher.versionOf(game.id));
  const playable = $derived(launcher.isPlayable(game.id));
  const step = $derived(launcher.stepOf(game.id));
  const image = $derived(version ? launcher.imageOf(game.id, version.id) : '');
  const program = $derived(launcher.programOf(game.id));
  const display = $derived(launcher.displayOf(game.id));
  const saves = $derived(launcher.snapshot?.saves[game.id]);

  const actions: Record<Step, { text: string; icon?: IconName; busy?: boolean; disabled?: boolean }> = {
    'not-playable': { text: 'Not playable yet', disabled: true },
    running: { text: 'Running', busy: true, disabled: true },
    'setting-up': { text: 'Setting up…', busy: true, disabled: true },
    'choose-discs': { text: 'Choose disc folder', icon: 'folder' },
    scanning: { text: 'Looking for the disc…', busy: true, disabled: true },
    'no-disc': { text: 'Choose disc folder', icon: 'folder' },
    'set-up': { text: 'Set up', icon: 'disc' },
    'choose-program': { text: 'Choose game program', icon: 'program' },
    play: { text: 'Play', icon: 'play' }
  };
  const action = $derived(actions[step]);

  const tiles = $derived<{ id: Tile; name: string; icon: IconName; value: string; line: string }[]>([
    { id: 'disc', name: 'Disc', icon: 'disc', value: image ? 'Found' : 'Not found', line: image ? fileName(image) : 'Your own disc image' },
    { id: 'saves', name: 'Saves', icon: 'save', value: saves?.bytes ? sizeText(saves.bytes) : 'None yet', line: saves?.modified ? `Changed ${dateText(saves.modified)}` : 'Made when you play' },
    { id: 'display', name: 'Display', icon: 'display', value: display === 'windowed' ? 'Window' : 'Full screen', line: 'Alt+Enter switches in the game' },
    { id: 'program', name: 'Game program', icon: 'program', value: program ? 'Chosen' : 'Missing', line: program ? fileName(program) : 'The native port' }
  ]);

  function fileName(path: string) {
    return path.split(/[\\/]/).pop() ?? path;
  }

  function sizeText(bytes: number) {
    return bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} kB` : `${(bytes / 1_000_000).toFixed(1)} MB`;
  }

  function dateText(seconds: number) {
    return new Date(seconds * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  }

  function moveBetweenTiles(event: KeyboardEvent) {
    const change = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (!change) return;
    event.preventDefault();
    const index = tiles.findIndex((entry) => entry.id === tile);
    tile = tiles[(index + change + tiles.length) % tiles.length].id;
    document.getElementById(`tile-${tile}`)?.focus();
  }
</script>

<div class="page">
  {#key game.id}
    <section class="band">
      <span class="picture" style={`background-image: url('/background-${game.id}.svg')`}></span>
      <div class="title">
        <div class="chips">
          <span class="chip">{game.year}</span>
          {#if playable && versions.length > 1}
            <select class="chip" aria-label="Version" value={version?.id} onchange={(event) => (launcher.selectedVersions[game.id] = event.currentTarget.value)}>
              {#each versions as entry (entry.id)}
                <option value={entry.id}>{entry.label}{launcher.runs(game.id, entry.id) ? '' : ' (not playable yet)'}</option>
              {/each}
            </select>
          {/if}
        </div>
        <h1>{game.series}</h1>
        <p>{game.name}</p>
      </div>
      <button class="primary main" disabled={action.disabled} onclick={() => launcher.advance(game.id)}>
        {#if action.busy}<span class="spinner"></span>{:else if action.icon}<Icon name={action.icon} size={20} />{/if}{action.text}
      </button>
    </section>
  {/key}

  {#if !playable}
    <section class="panel">
      <h2>Not playable yet</h2>
      <p class="muted">The native port of this game is not ready. It will show here once it can be played.</p>
    </section>
  {:else}
    <div class="tiles" role="tablist" aria-label="About this game" tabindex="-1" onkeydown={moveBetweenTiles}>
      {#each tiles as entry (entry.id)}
        <button id={`tile-${entry.id}`} class="tile" role="tab" aria-selected={tile === entry.id} aria-controls="tile-panel" tabindex={tile === entry.id ? 0 : -1} onclick={() => (tile = entry.id)}>
          <span class="tile-name"><Icon name={entry.icon} size={16} />{entry.name}</span>
          <span class="tile-value">{entry.value}</span>
          <span class="tile-line">{entry.line}</span>
        </button>
      {/each}
    </div>

    <div id="tile-panel" class="panel" role="tabpanel" aria-labelledby={`tile-${tile}`}>
      {#if tile === 'disc'}
        <h2>Disc</h2>
        <div class="setting">
          <div>
            <h3>{version?.label}</h3>
            <p class="path" title={image}>{image || 'No image of this version was found in the disc folder.'}</p>
          </div>
          {#if image && version && launcher.isSetUp(game.id, version.id)}
            <button disabled={!!launcher.settingUp || launcher.movingData} onclick={() => launcher.setUp(game.id, version.id)}>Set up again</button>
          {/if}
        </div>
        <div class="setting">
          <div>
            <h3>Disc folder</h3>
            <p class="path" title={launcher.snapshot?.config.disc_folder}>{launcher.snapshot?.config.disc_folder ?? 'Not chosen'}</p>
          </div>
          <button onclick={() => launcher.chooseDiscFolder()}>Choose folder</button>
        </div>
      {:else if tile === 'saves'}
        <h2>Saves</h2>
        <div class="setting">
          <div>
            <h3>Save folder</h3>
            <p>The game keeps its saves in a folder instead of a memory card.</p>
          </div>
          <button onclick={() => launcher.openSaves(game.id)}><Icon name="folder" size={16} />Open folder</button>
        </div>
      {:else if tile === 'display'}
        <h2>Display</h2>
        <div class="setting">
          <div>
            <h3>Start in</h3>
            <p>Alt+Enter switches between the two while you play.</p>
          </div>
          <div class="segmented">
            <button aria-pressed={display !== 'windowed'} onclick={() => launcher.setDisplay(game.id, 'borderless_fullscreen')}>Full screen</button>
            <button aria-pressed={display === 'windowed'} onclick={() => launcher.setDisplay(game.id, 'windowed')}>Window</button>
          </div>
        </div>
      {:else}
        <h2>Game program</h2>
        <div class="setting">
          <div>
            <h3>Native port</h3>
            <p class="path" title={program}>{program || 'Choose the program built by port/tools/build_sly2.py.'}</p>
          </div>
          <button onclick={() => launcher.chooseProgram(game.id)}>Choose program</button>
        </div>
      {/if}
    </div>
  {/if}
</div>

<style>
  .page { display: grid; gap: 12px; max-width: 1080px; margin: 0 auto; padding: 20px 28px 40px; }
  .band { position: relative; display: flex; align-items: center; justify-content: space-between; gap: 24px; min-height: 240px; padding: 28px 30px; overflow: hidden; border-radius: var(--radius); background: var(--ink-deep); }
  .picture { position: absolute; inset: 0; background-position: 50% 60%; background-size: cover; animation: arrive 0.5s var(--ease); }
  .picture::after { content: ''; position: absolute; inset: 0; background: linear-gradient(90deg, color-mix(in srgb, var(--ink) 72%, transparent), transparent 62%), linear-gradient(0deg, color-mix(in srgb, var(--ink) 65%, transparent), transparent 45%); }
  @keyframes arrive { from { scale: 1.04; } }
  .title, .main { position: relative; }
  .title { min-width: 0; }
  .title h1 { margin-top: 8px; color: var(--text); font-size: 2.5rem; line-height: 1.15; letter-spacing: -0.01em; }
  .title p { color: var(--text); font-size: 1.0625rem; }
  .chips { display: flex; gap: 8px; }
  .chip { display: inline-flex; align-items: center; min-height: 28px; padding: 4px 10px; border: 0; border-radius: var(--radius-small); background-color: color-mix(in srgb, var(--panel) 92%, transparent); color: var(--text); font: 600 0.75rem/1.2 var(--font); }
  select.chip { padding-right: 28px; appearance: none; cursor: pointer; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='m4 6 4 4 4-4' fill='none' stroke='%23b4b4bf' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E"); background-position: right 8px center; background-repeat: no-repeat; background-size: 13px; }
  .main { flex: none; min-width: 264px; min-height: 50px; font-size: 1.0625rem; }

  .tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; outline: none; }
  .tile { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 12px; align-items: center; padding: 12px 16px; border-radius: var(--radius); background: var(--panel); color: var(--soft); text-align: left; }
  .tile:hover:not([aria-selected='true']) { background: var(--panel-high); }
  .tile[aria-selected='true'], .tile[aria-selected='true']:hover { background: var(--on-fill); }
  .tile-name { display: inline-flex; align-items: center; gap: 8px; }
  [aria-selected='true'] .tile-name { color: var(--amber); }
  .tile-value { color: var(--gold); font-size: 0.9375rem; }
  .tile-line { grid-column: 1 / -1; overflow: hidden; color: var(--dim); font-size: 0.8125rem; font-weight: 400; text-overflow: ellipsis; }
  [aria-selected='true'] .tile-line { color: var(--soft); }

  @media (max-width: 1080px) {
    .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .main { min-width: 220px; }
  }
</style>

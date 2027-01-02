<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { namedTime, sizeText } from '../lib/format';
  import { gameById } from '../lib/games';
  import { launcher, type Step } from '../lib/launcher.svelte';
  import type { DisplayMode } from '../types';
  import Backups from './Backups.svelte';
  import BuildProgress from './BuildProgress.svelte';
  import Differences from './Differences.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import Menu, { type MenuItem } from './Menu.svelte';
  import SteamSetting from './SteamSetting.svelte';

  type Tile = 'saves' | 'backups' | 'logs' | 'storage';

  const resolutions = [1, 2, 3, 4, 5, 6, 7, 8];

  let tile = $state<Tile>('saves');

  const game = $derived(gameById(launcher.selectedGame));
  const changes = $derived(launcher.changesOf(game.id));
  const versions = $derived(launcher.versionsOf(game.id));
  const version = $derived(launcher.versionOf(game.id));
  const playable = $derived(launcher.isPlayable(game.id));
  const step = $derived(launcher.stepOf(game.id));
  const image = $derived(version ? launcher.imageOf(game.id, version.id) : '');
  const program = $derived(launcher.programOf(game.id));
  const included = $derived(launcher.isIncluded(game.id));
  const chosen = $derived(launcher.isChosen(game.id));
  const display = $derived(launcher.displayOf(game.id));
  const resolution = $derived(launcher.resolutionOf(game.id));
  const saves = $derived(launcher.snapshot?.saves[game.id]);
  const backups = $derived(launcher.snapshot?.backups[game.id] ?? []);
  const parts = $derived(launcher.snapshot?.storage[game.id] ?? []);
  const total = $derived(parts.reduce((sum, part) => sum + part.bytes, 0));
  const biggest = $derived(parts.toSorted((a, b) => b.bytes - a.bytes).at(0));
  const logs = $derived(launcher.snapshot?.logs[game.id]);
  const mods = $derived(launcher.modsOf(game.id).filter((entry) => entry.enabled).length);
  const withMods = $derived(launcher.playsWithMods(game.id));

  const actions: Record<
    Step,
    { text: string; icon?: IconName; busy?: boolean; disabled?: boolean; quiet?: boolean }
  > = {
    'not-playable': { text: 'Not playable yet', disabled: true },
    running: { text: 'Running', busy: true, disabled: true },
    building: { text: 'Stop', busy: true, quiet: true },
    'setting-up': { text: 'Checking the disc…', busy: true, disabled: true },
    scanning: { text: 'Looking for the disc…', busy: true, disabled: true },
    'choose-disc': { text: 'Set up from your disc', icon: 'disc' },
    build: { text: 'Build and play', icon: 'play' },
    play: { text: 'Play', icon: 'play' }
  };
  const action = $derived(actions[step]);

  // One thing at a time: while the game runs or is compiled, its disc and program stay as they are.
  const busy = $derived(
    !!launcher.build || !!launcher.settingUp || !!launcher.running || launcher.movingData
  );
  const menu = $derived<MenuItem[]>([
    {
      label: 'Choose disc image…',
      icon: 'disc',
      disabled: busy,
      run: () => void launcher.chooseDisc()
    },
    ...(image && step !== 'not-playable' && !included
      ? [
          {
            label: program ? 'Rebuild the game' : 'Build the game',
            icon: 'build' as const,
            disabled: busy,
            run: () => void launcher.rebuild(game.id)
          }
        ]
      : []),
    {
      label: 'Use a program already built…',
      icon: 'program',
      disabled: busy,
      run: () => void launcher.chooseProgram(game.id)
    },
    ...(included && chosen
      ? [
          {
            label: 'Use the included program',
            icon: 'program' as const,
            disabled: busy,
            run: () => void launcher.useIncludedProgram(game.id)
          }
        ]
      : []),
    {
      label: 'Open the logs',
      icon: 'folder',
      run: () => void launcher.openLogs(game.id)
    }
  ]);

  const tiles = $derived<{ id: Tile; name: string; icon: IconName; value: string; line: string }[]>(
    [
      {
        id: 'saves',
        name: 'Saves',
        icon: 'save',
        value: saves?.bytes ? sizeText(saves.bytes) : 'None yet',
        line: saves?.modified ? `Changed ${dateText(saves.modified)}` : 'Made when you play'
      },
      {
        id: 'backups',
        name: 'Backups',
        icon: 'copy',
        value: String(backups.length),
        line: backups.length ? namedTime(backups[0].name) : 'Back up your saves any time'
      },
      {
        id: 'logs',
        name: 'Logs',
        icon: 'logs',
        value: logs?.crashed ? 'Crashed' : logs?.runs ? String(logs.runs) : 'None yet',
        line: logs?.crashed ? 'See what to send us' : 'What the game printed'
      },
      {
        id: 'storage',
        name: 'Storage',
        icon: 'folder',
        value: total ? sizeText(total) : '0',
        line:
          total && biggest
            ? `${biggest.label} ${Math.round((biggest.bytes / total) * 100)}%`
            : 'Nothing installed yet'
      }
    ]
  );

  function dateText(seconds: number) {
    return new Date(seconds * 1000).toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'short'
    });
  }

  // What is left to do, as long as there is something the player can do about it.
  const steps = $derived(
    step === 'choose-disc' || step === 'build' || step === 'building' || step === 'setting-up'
      ? [
          { name: 'Setup done', done: !!image && step !== 'setting-up' },
          { name: 'Game built', done: !!program }
        ]
      : []
  );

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
      <span
        class="picture"
        style={`background-image: url('${game.art?.banner ?? `/background-${game.id}.svg`}')`}
      ></span>
      <div class="title">
        <h1><span>{game.series}</span> <span>{game.name}</span></h1>
        <div class="facts">
          <span>{game.laterYears?.[version?.id ?? ''] ?? game.year}</span>
          {#if playable && versions.length > 1}
            <select
              class="fact"
              aria-label="Version"
              value={version?.id}
              onchange={(event) => (launcher.selectedVersions[game.id] = event.currentTarget.value)}
            >
              {#each versions as entry (entry.id)}
                <option value={entry.id}>
                  {entry.label}{launcher.runs(game.id, entry.id) ? '' : ' (not playable yet)'}
                </option>
              {/each}
            </select>
          {/if}
          {#if playable}
            <select
              class="fact"
              aria-label="Start in"
              title="Alt+Enter switches between the two while you play"
              value={display === 'windowed' ? 'windowed' : 'borderless_fullscreen'}
              onchange={(event) =>
                launcher.setDisplay(game.id, event.currentTarget.value as DisplayMode)}
            >
              <option value="borderless_fullscreen">Full screen</option>
              <option value="windowed">Window</option>
            </select>
            <select
              class="fact"
              aria-label="Resolution"
              title="Auto matches the screen. Choose a lower one if the game is slow."
              value={resolution ?? 0}
              onchange={(event) =>
                launcher.setResolution(game.id, Number(event.currentTarget.value) || null)}
            >
              <option value={0}>Auto resolution</option>
              {#each resolutions as times (times)}
                <option value={times}>{times}× resolution</option>
              {/each}
            </select>
          {/if}
        </div>
      </div>
      <div class="go">
        <div class="go-row">
          <button
            class={['main', { primary: !action.quiet }]}
            disabled={action.disabled}
            onclick={() => launcher.advance(game.id)}
          >
            {#if action.busy}<span class="spinner"></span>{:else if action.icon}<Icon
                name={action.icon}
                size={22}
              />{/if}{action.text}
          </button>
          {#if playable}<Menu items={menu} />{/if}
        </div>
        {#if step === 'play' && launcher.isModdable(game.id)}
          <button
            class={['mods', { on: withMods }]}
            aria-pressed={withMods}
            title={withMods
              ? 'Play starts the game with your mods'
              : 'Play starts the game without mods'}
            onclick={() => launcher.switchMod(game.id, !withMods)}
          >
            <Icon name="mods" size={16} />Mods<span class="count">{mods}</span>
          </button>
        {/if}
      </div>
      {#if launcher.build?.game === game.id}<BuildProgress build={launcher.build} />{/if}
      {#if steps.length}
        <ol class="steps" aria-label="Setting the game up">
          {#each steps as entry (entry.name)}
            <li class={{ done: entry.done }}>{entry.name}</li>
          {/each}
        </ol>
      {/if}
    </section>
  {/key}

  {#if !playable}
    <section class="panel">
      <h2>Not playable yet</h2>
      <p class="muted">
        The native port of this game is not ready. It will show here once it can be played.
      </p>
    </section>
  {:else}
    <div
      class="tiles"
      role="tablist"
      aria-label="About this game"
      tabindex="-1"
      onkeydown={moveBetweenTiles}
    >
      {#each tiles as entry (entry.id)}
        <button
          id={`tile-${entry.id}`}
          class="tile"
          role="tab"
          aria-selected={tile === entry.id}
          aria-controls="tile-panel"
          tabindex={tile === entry.id ? 0 : -1}
          onclick={() => (tile = entry.id)}
        >
          <span class="tile-name"><Icon name={entry.icon} size={16} />{entry.name}</span>
          <span class="tile-value">{entry.value}</span>
          <span class="tile-line">{entry.line}</span>
        </button>
      {/each}
    </div>

    <div id="tile-panel" class="panel" role="tabpanel" aria-labelledby={`tile-${tile}`}>
      {#if tile === 'saves'}
        <h2>Saves</h2>
        <div class="setting">
          <div>
            <h3>Save folder</h3>
            <p>The game keeps its saves in a folder instead of a memory card.</p>
          </div>
          <button onclick={() => launcher.openSaves(game.id)}>
            <Icon name="folder" size={16} />Open folder
          </button>
        </div>
      {:else if tile === 'backups'}
        <Backups game={game.id} {busy} />
      {:else if tile === 'logs'}
        <h2>Logs</h2>
        <div class="setting">
          <div>
            <h3>{logs?.crashed ? 'The game crashed last time' : 'Log folder'}</h3>
            <p>
              {logs?.crashed
                ? 'Your saves are kept. Send us the newest log and say what you were doing.'
                : 'What the game printed on its last runs, to send along with a report.'}
            </p>
          </div>
          <button onclick={() => launcher.openLogs(game.id)}>
            <Icon name="folder" size={16} />Open folder
          </button>
        </div>
      {:else}
        <h2>Storage</h2>
        {#each parts as part (part.label)}
          <div class="setting">
            <div><h3>{part.label}</h3></div>
            <p>{sizeText(part.bytes)}</p>
          </div>
        {/each}
        <div class="setting">
          <div>
            <h3>{program ? 'Game program' : 'Game program: not built yet'}</h3>
            <p class="path" title={program}>
              {program || 'It is compiled on this computer from your own disc.'}
            </p>
            {#if included}
              <p>
                {chosen
                  ? 'You picked this program: updates of the launcher do not change it.'
                  : 'It is updated with the launcher.'}
              </p>
            {/if}
          </div>
          {#if included && chosen}
            <button disabled={busy} onclick={() => launcher.useIncludedProgram(game.id)}>
              Use the included one
            </button>
          {:else if !included && image && step !== 'not-playable'}
            <button disabled={busy} onclick={() => launcher.rebuild(game.id)}>
              <Icon name="build" size={16} />{program ? 'Rebuild' : 'Build'}
            </button>
          {/if}
        </div>
      {/if}
    </div>

    <section class="shortcuts" aria-label="Start it from elsewhere">
      <SteamSetting game={game.id} />
      <div class="setting">
        <div>
          <h3>Desktop shortcut</h3>
          <p>A shortcut on your desktop that starts this game without this window.</p>
        </div>
        <button onclick={() => void launcher.createShortcut(game.id)}>Create shortcut</button>
      </div>
    </section>

    {#if changes.length}<Differences game={game.id} {changes} />{/if}
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 20px;
    max-width: 920px;
    margin: 0 auto;
    padding: 20px 28px 60px;
  }
  .band {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    /* the name shrinks to stay beside the button; the steps and the progress take lines of their own */
    align-items: center;
    gap: 16px 24px;
    min-height: 240px;
    padding: 28px;
    overflow: hidden;
    border-radius: var(--radius);
    background: var(--ink-deep);
    box-shadow: 0 22px 36px -20px rgb(0 0 0 / 0.6);
  }
  .picture {
    position: absolute;
    inset: 0;
    /* The band is wider than the picture, and the faces are in its upper part. */
    background-position: 50% 25%;
    background-size: cover;
    opacity: 0.6;
    animation: arrive 0.5s var(--ease);
  }
  .picture::after {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(
      180deg,
      color-mix(in srgb, var(--ink) 30%, transparent),
      color-mix(in srgb, var(--ink) 70%, transparent)
    );
  }
  @keyframes arrive {
    from {
      scale: 1.04;
    }
  }
  .title,
  .go {
    position: relative;
  }
  .title {
    display: grid;
    justify-items: start;
    flex: 0 1 auto;
    gap: 6px;
    min-width: 0;
    /* The name is written on the picture: the shadow keeps it readable on a light part. */
    text-shadow: 0 2px 18px rgb(0 0 0 / 0.8);
    text-align: left;
  }
  .title h1 {
    color: var(--text);
    font-size: clamp(26px, 3.4vw, 40px);
    line-height: 1.15;
  }
  .title h1 span {
    display: block;
  }
  .facts,
  .facts select.fact {
    color: var(--accent-text);
    font: 600 0.75rem/1.2 var(--font);
    letter-spacing: 0.14em;
    text-transform: uppercase;
  }
  .facts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  select {
    min-height: 40px;
    min-width: 112px;
    padding: 8px 28px 8px 14px;
    border: 0;
    border-radius: var(--radius-small);
    background-color: var(--control);
    color: var(--text);
    font: 600 0.875rem/1.2 var(--font);
    appearance: none;
    cursor: pointer;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath d='m4 6 4 4 4-4' fill='none' stroke='%23b4b4bf' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
    background-position: right 8px center;
    background-repeat: no-repeat;
    background-size: 13px;
  }
  .facts select.fact {
    field-sizing: content;
    min-width: 0;
    min-height: 24px;
    padding: 2px 20px 2px 4px;
    background-color: transparent;
    background-position: right 2px center;
  }
  .go {
    display: grid;
    justify-items: center;
    gap: 10px;
    margin-left: auto;
    --control: var(--control-panel);
    --control-high: var(--control-panel-high);
  }
  .go-row {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .go-row :global(.trigger) {
    width: 44px;
    height: 44px;
    background: rgb(0 0 0 / 0.45);
  }
  .main {
    min-width: 13.5rem;
    gap: 12px;
    padding: 16px 46px;
    font-size: 1.375rem;
    font-weight: 700;
    transition:
      background-color 0.15s,
      translate 0.15s var(--ease),
      box-shadow 0.2s;
  }
  .main.primary:hover:not(:disabled) {
    translate: 0 -2px;
    box-shadow: 0 12px 28px color-mix(in srgb, var(--accent) 38%, transparent);
  }
  .mods {
    gap: 10px;
    height: 44px;
    font-size: 0.9375rem;
    color: var(--soft);
  }
  .mods.on,
  .mods.on:hover {
    background: var(--on-fill);
    color: var(--text);
  }
  .count {
    min-width: 20px;
    padding: 2px 6px;
    border-radius: 10px;
    background: var(--control-high);
    font-size: 0.75rem;
  }
  .on .count {
    background: var(--accent);
    color: var(--on-accent);
  }

  .tiles {
    display: grid;
    grid-auto-columns: minmax(0, 1fr);
    grid-auto-flow: column;
    gap: 12px;
    outline: none;
  }
  .tile {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 2px 8px;
    align-items: baseline;
    min-width: 0;
    padding: 11px 16px;
    border-radius: var(--radius);
    background: var(--panel);
    color: var(--soft);
    text-align: left;
  }
  .tile:hover:not([aria-selected='true']) {
    background: var(--panel-high);
  }
  .tile[aria-selected='true'],
  .tile[aria-selected='true']:hover {
    background: var(--on-fill);
  }
  .tile-name {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  [aria-selected='true'] .tile-name {
    color: var(--accent-text);
  }
  .tile-name :global(svg) {
    flex: none;
  }
  .tile-value {
    color: var(--accent-light);
    font-size: 1.0625rem;
  }
  .tile-line {
    grid-column: 1 / -1;
    overflow: hidden;
    color: var(--dim);
    font-size: 0.8125rem;
    font-weight: 400;
    text-overflow: ellipsis;
  }
  [aria-selected='true'] .tile-line {
    color: var(--soft);
  }

  .steps {
    position: relative;
    flex: 1 0 100%;
    justify-content: flex-end;
    display: flex;
    flex-wrap: wrap;
    gap: 6px 22px;
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: 0.8125rem;
    color: var(--soft);
  }
  .steps li {
    display: flex;
    align-items: center;
    gap: 7px;
  }
  .steps li::before {
    content: '';
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: color-mix(in srgb, currentColor 30%, transparent);
  }
  .steps li.done {
    color: var(--ok);
  }
  .steps li.done::before {
    content: '✓';
    display: grid;
    place-items: center;
    background: var(--ok);
    color: var(--ink);
    font-size: 0.625rem;
    font-weight: 700;
  }

  /* Four across; two where they would be cut. */
  @media (max-width: 1100px) {
    .title {
      max-width: calc(100% - 17rem);
    }
    .main {
      min-width: 10rem;
      padding-inline: 28px;
    }
    .tiles {
      grid-auto-flow: row;
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>

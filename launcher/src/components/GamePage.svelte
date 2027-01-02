<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { sizeText } from '../lib/format';
  import { gameById } from '../lib/games';
  import { launcher, type Step } from '../lib/launcher.svelte';
  import BuildProgress from './BuildProgress.svelte';
  import Differences from './Differences.svelte';
  import Icon, { type IconName } from './Icon.svelte';
  import Menu, { type MenuItem } from './Menu.svelte';
  import SteamSetting from './SteamSetting.svelte';

  type Tile = 'saves' | 'logs' | 'display' | 'program';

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
        id: 'logs',
        name: 'Logs',
        icon: 'logs',
        value: logs?.crashed ? 'Crashed' : logs?.runs ? String(logs.runs) : 'None yet',
        line: logs?.crashed ? 'See what to send us' : 'What the game printed'
      },
      {
        id: 'display',
        name: 'Display',
        icon: 'display',
        value: display === 'windowed' ? 'Window' : 'Full screen',
        line: resolution ? `${resolution}× resolution` : 'Automatic resolution'
      },
      {
        id: 'program',
        name: 'Program',
        icon: 'program',
        value: chosen ? 'Your own' : included ? 'Included' : program ? 'Built' : 'Not built',
        line:
          included && !chosen
            ? 'Comes with the launcher'
            : program
              ? fileName(program)
              : 'Compiled on this computer'
      }
    ]
  );

  function fileName(path: string) {
    return path.split(/[\\/]/).pop() ?? path;
  }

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
          <span>{game.year}</span>
          {#if playable && versions.length > 1}
            <select
              class="region"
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
      {:else if tile === 'display'}
        <h2>Display</h2>
        <div class="setting">
          <div>
            <h3>Start in</h3>
            <p>Alt+Enter switches between the two while you play.</p>
          </div>
          <div class="segmented">
            <button
              aria-pressed={display !== 'windowed'}
              onclick={() => launcher.setDisplay(game.id, 'borderless_fullscreen')}
            >
              Full screen
            </button>
            <button
              aria-pressed={display === 'windowed'}
              onclick={() => launcher.setDisplay(game.id, 'windowed')}
            >
              Window
            </button>
          </div>
        </div>
        <div class="setting">
          <div>
            <h3>Resolution</h3>
            <p>
              Auto matches the screen or window you play on. Choose a lower one if the game is slow.
            </p>
          </div>
          <select
            aria-label="Resolution"
            value={resolution ?? 0}
            onchange={(event) =>
              launcher.setResolution(game.id, Number(event.currentTarget.value) || null)}
          >
            <option value={0}>Auto</option>
            {#each resolutions as times (times)}
              <option value={times}>{times}×</option>
            {/each}
          </select>
        </div>
      {:else}
        <h2>Game program</h2>
        <div class="setting">
          <div>
            <h3>{program ? 'In use' : 'Not built yet'}</h3>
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
    flex-direction: column;
    align-items: center;
    gap: 16px;
    padding: 34px 28px 30px;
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
    justify-items: center;
    gap: 6px;
    max-width: 100%;
    padding: 18px 30px;
    border-radius: var(--radius);
    background: var(--panel);
    box-shadow: 0 8px 24px rgb(0 0 0 / 0.35);
    text-align: center;
  }
  .title h1 {
    color: var(--text);
    font-size: clamp(26px, 3.4vw, 40px);
    line-height: 1.15;
  }
  .title h1 span {
    display: inline-block;
  }
  .facts,
  .facts select.region {
    color: var(--accent-text);
    font: 600 0.75rem/1.2 var(--font);
    letter-spacing: 0.14em;
    text-transform: uppercase;
  }
  .facts {
    display: flex;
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
  .facts select.region {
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
    margin-top: 8px;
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
  @media (max-width: 960px) {
    .tiles {
      grid-auto-flow: row;
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
</style>

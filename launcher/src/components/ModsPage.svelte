<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { sizeText } from '../lib/format';
  import { gameById } from '../lib/games';
  import { launcher } from '../lib/launcher.svelte';
  import Icon from './Icon.svelte';
  import Switch from './Switch.svelte';

  /** The mod whose removal waits for a second click. */
  let removing = $state('');

  const game = $derived(gameById(launcher.selectedGame));
  const moddable = $derived(launcher.isModdable(game.id));
  const mods = $derived(launcher.modsOf(game.id));
  const offers = $derived(launcher.offers[game.id]?.filter((offer) => offer.installed === null));
  const withMods = $derived(launcher.playsWithMods(game.id));

  function remove(name: string) {
    if (removing !== name) {
      removing = name;

      return;
    }

    removing = '';
    void launcher.removeMod(game.id, name);
  }
</script>

<div class="page">
  <header>
    <h1>{game.series}: {game.name}</h1>
    <p class="muted">
      {moddable ? 'Add mods, switch them on, and play.' : 'Mods come once this game can be played.'}
    </p>
  </header>

  {#if moddable}
    <section class="panel">
      <div class="heading">
        <h2>Get mods</h2>
        <button
          disabled={launcher.lookingForMods || !!launcher.installing}
          onclick={() => launcher.lookForMods(game.id, true)}
        >
          {#if launcher.lookingForMods}<span class="spinner"></span>Looking…{:else}<Icon
              name="scan"
              size={16}
            />Look again{/if}
        </button>
      </div>
      {#if launcher.offersError}<p class="problem" role="status">{launcher.offersError}</p>{/if}
      {#each offers ?? [] as offer (offer.id)}
        <div class="setting">
          <div class="about">
            <h3>{offer.title}</h3>
            <p>{offer.description ?? 'Mod'}</p>
            <p>{offer.version}, {sizeText(offer.bytes)}</p>
            {#if offer.problem}<p class="problem">{offer.problem}.</p>{/if}
          </div>
          <button
            disabled={!!launcher.installing || !!offer.problem}
            onclick={() => launcher.installMod(game.id, offer)}
          >
            {#if launcher.installing === offer.id}<span class="spinner"
              ></span>Installing…{:else}<Icon name="update" size={16} />Install{/if}
          </button>
        </div>
      {:else}
        {#if offers}<p class="muted">
            {launcher.offers[game.id]?.length
              ? 'You have every mod there is.'
              : 'No mods are published yet.'}
          </p>{/if}
      {/each}
    </section>

    <section class="panel">
      <h2>Add your own</h2>
      <div class="setting">
        <div>
          <h3>Mod or texture pack</h3>
          <p>
            A built mod, or a folder of PNG pictures named after the textures they replace. It is
            copied, so your folder stays as it is.
          </p>
          <p>A mod is a program with the game's rights: add only one from people you trust.</p>
        </div>
        <button onclick={() => launcher.addMod(game.id)}>
          <Icon name="folder" size={16} />Folder…
        </button>
      </div>
    </section>

    {#if !withMods}
      <div class="notice" role="status">
        <p>Play starts the game without mods.</p>
        <button onclick={() => launcher.switchMod(game.id, true)}>Turn on</button>
      </div>
    {/if}

    <section class="panel">
      <div class="heading">
        <h2>My mods</h2>
        <button onclick={() => launcher.openMods(game.id)}>
          <Icon name="folder" size={16} />Open folder
        </button>
      </div>
      {#each mods as entry (entry.name)}
        {@const newer = launcher.updateOf(game.id, entry.name)}
        <div class="setting">
          <Switch
            on={entry.enabled}
            label={entry.title ?? entry.name}
            onchange={(on) => launcher.switchMod(game.id, on, entry.name)}
          />
          <div class={['about', { off: !entry.enabled || !withMods }]}>
            <h3>{entry.title ?? entry.name}</h3>
            {#if entry.kind === 'native'}
              <p>{entry.description ?? 'Mod'}</p>
              {#if entry.version}<p>
                  {entry.version}{newer ? `, ${newer.version} is out` : ''}
                </p>{/if}
              {#if entry.problem}<p class="problem">
                  The game left it out: {entry.problem}.
                </p>{/if}
            {:else}
              <p>
                {entry.textures}
                {entry.textures === 1 ? 'texture' : 'textures'}{entry.textures
                  ? `, ${sizeText(entry.bytes)}`
                  : ': nothing the game can use'}
              </p>
            {/if}
          </div>
          {#if newer && entry.kind === 'native'}<button
              class="primary"
              disabled={!!launcher.installing}
              onclick={() => launcher.installMod(game.id, newer)}
            >
              {#if launcher.installing === entry.name}<span class="spinner"
                ></span>Updating…{:else}<Icon name="update" size={16} />Update{/if}
            </button>{/if}
          <button
            class={{ sure: removing === entry.name }}
            onclick={() => remove(entry.name)}
            onblur={() => (removing = '')}
          >
            <Icon name="remove" size={16} />{removing === entry.name ? 'Delete it?' : 'Remove'}
          </button>
        </div>
      {:else}
        <p class="muted">No mods yet.</p>
      {/each}
      {#if mods.filter((entry) => entry.kind === 'textures').length > 1}<p class="note">
          When two packs replace the same texture, the first in this list is used.
        </p>{/if}
    </section>
  {:else}
    <section class="panel">
      <h2>Not moddable yet</h2>
      <p class="muted">The native port of this game is not ready.</p>
    </section>
  {/if}
</div>

<style>
  .page {
    display: grid;
    gap: 16px;
    max-width: 880px;
    margin: 0 auto;
    padding: 20px 28px 40px;
  }
  .heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .notice {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 8px 8px 8px 22px;
    border-radius: var(--radius);
    background: var(--on-fill);
    font-size: 0.875rem;
    --control: var(--control-panel);
    --control-high: var(--control-panel-high);
  }
  .setting > .about {
    flex: 1;
    min-width: 0;
  }
  .setting > :global([role='switch']) {
    flex: none;
  }
  .problem {
    color: var(--error);
  }
  .about.off {
    opacity: 0.6;
  }
  .note {
    padding-top: 8px;
    color: var(--dim);
    font-size: 0.8125rem;
  }
  .sure {
    color: var(--error);
  }
</style>

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { getCurrentWindow } from '@tauri-apps/api/window';

  import { launcher } from '../lib/launcher.svelte';
  import Icon from './Icon.svelte';

  // macOS draws its window buttons over the header (tauri.conf.json, titleBarStyle).
  const onMac = navigator.userAgent.includes('Macintosh');
  const tabs = [
    { id: 'games', name: 'Games' },
    { id: 'mods', name: 'Mods' },
    { id: 'settings', name: 'Settings' }
  ] as const;

  // The top bar takes the place of the system's title bar, with the window buttons in it.
  const ownTitleBar = $derived(!onMac && launcher.preferences?.system_title_bar === false);

  $effect(() => {
    const system = launcher.preferences?.system_title_bar;

    if (system === undefined) return;
    // macOS keeps its own window buttons, over the top bar or in a bar of their own.
    if (onMac) void getCurrentWindow().setTitleBarStyle(system ? 'visible' : 'overlay');
    else void getCurrentWindow().setDecorations(system);
  });
</script>

<header
  class:mac={onMac && !launcher.preferences?.system_title_bar}
  data-region="bar"
  data-tauri-drag-region
>
  <img src="/logo.png" alt="" data-tauri-drag-region />
  <span class="logo" data-tauri-drag-region><b>Open</b>Thievius</span>
  <span class="version" data-tauri-drag-region>{__LAUNCHER_VERSION__}</span>
  <nav aria-label="Pages">
    {#each tabs as tab (tab.id)}
      <button
        aria-current={launcher.page === tab.id ? 'page' : undefined}
        onclick={() => (launcher.page = tab.id)}
      >
        <Icon name={tab.id} />{tab.name}{#if tab.id === 'mods' && launcher.hasModUpdates()}<span
            class="news"
            role="img"
            aria-label="Updates"
          ></span>{/if}
      </button>
    {/each}
  </nav>
  <span class="space" data-tauri-drag-region></span>
  {#if launcher.update}
    <button
      class="primary"
      disabled={!!launcher.running || !!launcher.build}
      onclick={() => launcher.showUpdate()}
    >
      <Icon name="update" />Update
    </button>
  {/if}
  <button
    disabled={launcher.scanning || !launcher.snapshot?.config.disc_folder}
    onclick={() => launcher.scan()}
  >
    {#if launcher.scanning}<span class="spinner"></span>Scanning…{:else}<Icon name="scan" />Scan
      discs{/if}
  </button>
  {#if ownTitleBar}
    <button aria-label="Minimize" onclick={() => void getCurrentWindow().minimize()}>–</button>
    <button aria-label="Maximize" onclick={() => void getCurrentWindow().toggleMaximize()}>
      □
    </button>
    <button aria-label="Close" onclick={() => void getCurrentWindow().close()}>✕</button>
  {/if}
</header>

<style>
  .news {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--accent);
  }
  img {
    width: 32px;
    height: 32px;
  }
  header {
    display: flex;
    align-items: center;
    gap: 6px;
    height: var(--header);
    padding: 0 16px 0 20px;
  }
  header.mac {
    padding-left: 92px;
  }
  .logo {
    font-size: 1.1875rem;
    font-weight: 650;
    letter-spacing: -0.02em;
  }
  .logo b {
    color: var(--accent-text);
    font-weight: inherit;
  }
  .version {
    margin: 0 14px 0 4px;
    padding: 2px 6px;
    border-radius: var(--radius-tiny);
    background: var(--ink-deep);
    color: var(--accent-text);
    font-size: 0.6875rem;
    font-weight: 600;
  }
  nav {
    display: flex;
    gap: 6px;
  }
  .space {
    flex: 1;
    align-self: stretch;
  }
  button {
    min-height: 34px;
    padding: 6px 14px;
    color: var(--accent-text);
    font-weight: 500;
  }
  button.primary {
    color: var(--on-accent);
  }
  button[aria-current],
  button[aria-current]:hover:not(:disabled) {
    background: var(--accent);
    color: var(--on-accent);
  }
</style>

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { launcher } from '../lib/launcher.svelte';

  const channel = $derived(launcher.snapshot?.update_channel);
</script>

<div class="page">
  <h1>Settings</h1>
  <section class="panel">
    <h2>Folders</h2>
    <div class="setting">
      <div>
        <h3>Disc images</h3>
        <p>The launcher looks for your discs in this folder and the folders in it.</p>
        <p class="path" title={launcher.snapshot?.config.disc_folder}>
          {launcher.snapshot?.config.disc_folder ?? 'Not chosen'}
        </p>
      </div>
      <button onclick={() => launcher.chooseDiscFolder()}>Choose folder</button>
    </div>
    <div class="setting">
      <div>
        <h3>Launcher data</h3>
        <p>
          Settings, set up games and saves. To move them, choose an empty folder: everything is
          copied and checked before the old folder is removed.
        </p>
        <p class="path" title={launcher.snapshot?.data_root}>
          {launcher.snapshot?.data_root ?? ''}
        </p>
      </div>
      <button
        disabled={launcher.movingData || !!launcher.settingUp || !!launcher.running}
        onclick={() => launcher.moveData()}
      >
        {launcher.movingData ? 'Moving…' : 'Move'}
      </button>
    </div>
  </section>
  <section class="panel">
    <h2>Updates</h2>
    {#if channel}
      <div class="setting">
        <div>
          <h3>Channel</h3>
          <p>
            Development builds come first and are less tested. You can go back to Stable at any
            time.
          </p>
        </div>
        <div class="segmented">
          <button
            aria-pressed={channel === 'stable'}
            disabled={launcher.checkingUpdate}
            onclick={() => launcher.setUpdateChannel('stable')}
          >
            Stable
          </button>
          <button
            aria-pressed={channel === 'dev'}
            disabled={launcher.checkingUpdate}
            onclick={() => launcher.setUpdateChannel('dev')}
          >
            Development
          </button>
        </div>
      </div>
      <div class="setting">
        <div>
          <h3>This launcher</h3>
          <p>{__LAUNCHER_VERSION__}. It looks for a newer one each time it starts.</p>
        </div>
        <button
          disabled={launcher.checkingUpdate || !!launcher.running || !!launcher.build}
          onclick={() => launcher.checkUpdate()}
        >
          {launcher.checkingUpdate ? 'Looking…' : 'Look for updates'}
        </button>
      </div>
    {:else}
      <p class="muted">
        Only the AppImage updates itself. This launcher is updated with the folder it was built in.
      </p>
    {/if}
  </section>
  {#if launcher.scanErrors.length > 0}
    <section class="panel">
      <h2>Files that could not be read</h2>
      {#each launcher.scanErrors as error, index (index)}<p class="muted">{error}</p>{/each}
    </section>
  {/if}
  <p class="muted">OpenThievius {__LAUNCHER_VERSION__}</p>
</div>

<style>
  .page {
    display: grid;
    gap: 16px;
    max-width: 800px;
    margin: 0 auto;
    padding: 24px 28px 40px;
  }
</style>

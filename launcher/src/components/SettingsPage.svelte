<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
  import { launcher } from '../lib/launcher.svelte';
  import { themes } from '../lib/look';
  import SteamSetting from './SteamSetting.svelte';
  import Switch from './Switch.svelte';

  const tabs = [
    { id: 'general', name: 'General' },
    { id: 'updates', name: 'Updates' },
    { id: 'folders', name: 'Folders' }
  ] as const;
  const onMac = navigator.userAgent.includes('Macintosh');

  let tab = $state<(typeof tabs)[number]['id']>('general');

  const preferences = $derived(launcher.preferences);
  const channel = $derived(launcher.snapshot?.update_channel);
</script>

<div class="page">
  <h1>Settings</h1>
  <div class="segmented" role="group" aria-label="Settings">
    {#each tabs as entry (entry.id)}
      <button aria-pressed={tab === entry.id} onclick={() => (tab = entry.id)}>
        {entry.name}
      </button>
    {/each}
  </div>
  {#if tab === 'general' && preferences}
    <section class="panel">
      <h2>General</h2>
      <div class="setting">
        <div>
          <h3>Theme</h3>
          <p>The colours of the launcher.</p>
        </div>
        <div class="segmented">
          {#each themes as entry (entry.id)}
            <button
              aria-pressed={preferences.theme === entry.id}
              onclick={() => launcher.savePreferences({ theme: entry.id })}
            >
              {entry.name}
            </button>
          {/each}
        </div>
      </div>
      {#if !onMac}
        <div class="setting">
          <div>
            <h3>Title bar</h3>
            <p>Window buttons in the launcher's top bar, or the system's own bar.</p>
          </div>
          <div class="segmented">
            <button
              aria-pressed={!preferences.system_title_bar}
              onclick={() => launcher.savePreferences({ system_title_bar: false })}
            >
              Seamless
            </button>
            <button
              aria-pressed={preferences.system_title_bar}
              onclick={() => launcher.savePreferences({ system_title_bar: true })}
            >
              System
            </button>
          </div>
        </div>
      {/if}
      <div class="setting">
        <div>
          <h3>Game colours</h3>
          <p>Each game's own colour instead of the blue.</p>
        </div>
        <Switch
          label="Game colours"
          on={preferences.game_colors}
          onchange={(on) => void launcher.savePreferences({ game_colors: on })}
        />
      </div>
      <div class="setting">
        <div>
          <h3>Christmas mode</h3>
          <p>Gentle snow over the window.</p>
        </div>
        <Switch
          label="Christmas mode"
          on={preferences.christmas}
          onchange={(on) => void launcher.savePreferences({ christmas: on })}
        />
      </div>
      <SteamSetting />
    </section>
  {:else if tab === 'updates' && preferences}
    <section class="panel">
      <h2>Updates</h2>
      <div class="setting">
        <div>
          <h3>Look for updates at start</h3>
          <p>Nothing is installed without your click.</p>
        </div>
        <Switch
          label="Look for updates at start"
          on={preferences.check_updates}
          onchange={(on) => void launcher.savePreferences({ check_updates: on })}
        />
      </div>
      <div class="setting">
        <div>
          <h3>Look for mod updates at start</h3>
          <p>The Mods page still looks when you ask.</p>
        </div>
        <Switch
          label="Look for mod updates at start"
          on={preferences.check_mod_updates}
          onchange={(on) => void launcher.savePreferences({ check_mod_updates: on })}
        />
      </div>
      <div class="setting">
        <div>
          <h3>Update mods automatically</h3>
          <p>Newer versions go in by themselves before you play.</p>
        </div>
        <Switch
          label="Update mods automatically"
          on={preferences.auto_update_mods}
          onchange={(on) => void launcher.savePreferences({ auto_update_mods: on })}
        />
      </div>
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
            <p>{__LAUNCHER_VERSION__}</p>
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
          Only the AppImage updates itself. This launcher is updated with the folder it was built
          in.
        </p>
      {/if}
      <button class="releases" onclick={() => launcher.openReleases()}>Releases</button>
    </section>
  {:else}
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
  {/if}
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
  .segmented {
    justify-self: start;
  }
  .releases {
    justify-self: start;
  }
</style>

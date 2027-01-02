<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts" module>
  const shapes = {
    games: 'M3 4h4v16H3zM9.5 4h4v16h-4zM16 5l3.8-1 4 15.2-3.8 1z',
    settings:
      'M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
    scan: 'M20 12a8 8 0 1 1-2.4-5.7M20 3v5h-5',
    disc: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
    save: 'M4 4h12l4 4v12H4zM8 4v5h7V4M8 20v-6h8v6',
    display: 'M3 5h18v11H3zM8 20h8M12 16v4',
    program: 'M3 5h18v14H3zM7 10l3 2.5L7 15M12.5 15H17',
    copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
    logs: 'M6 3h12v18H6zM9 8h6M9 12h6M9 16h4',
    folder: 'M3 6h6l2 2.5h10V19H3z',
    close: 'M6 6l12 12M18 6L6 18',
    mods: 'M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19zM13.5 7l3.5 3.5',
    picture: 'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 8.5h.01',
    build: 'M14 6l4 4M12 4l8 8-3 3-3-3-9 9-3-3 9-9-3-3z',
    remove: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
    down: 'M6 9l6 6 6-6',
    update: 'M12 4v11M7 10.5l5 5 5-5M5 20h14',
    more: 'M5 12h.01M12 12h.01M19 12h.01'
  };
  export type IconName = keyof typeof shapes | 'play';
</script>

<script lang="ts">
  let { name, size = 18 }: { name: IconName; size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
  {#if name === 'play'}
    <path d="M6 3.5v17L21 12z" fill="currentColor" />
  {:else}
    <path
      d={shapes[name]}
      fill="none"
      stroke="currentColor"
      stroke-width={name === 'more' ? 3.2 : 1.8}
      stroke-linecap="round"
      stroke-linejoin="round"
    />
  {/if}
</svg>

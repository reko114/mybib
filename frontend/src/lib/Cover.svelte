<script lang="ts">
  import type { Item } from './types';

  let {
    item,
    size = 'thumb'
  }: {
    item: Pick<Item, 'id' | 'title' | 'media_type' | 'cover_url' | 'updated_at'>;
    size?: 'thumb' | 'large';
  } = $props();

  const src = $derived(
    item.cover_url ? `${item.cover_url}?v=${encodeURIComponent(item.updated_at)}` : null
  );
</script>

{#if src}
  <img class={`cover cover-${size}`} src={src} alt={item.title} loading="lazy" />
{:else}
  <span class={`cover cover-${size} cover-placeholder`} aria-hidden="true">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
      <path d="M5 4h9a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Z" />
      <path d="M5 17a3 3 0 0 1 3-3h9" />
    </svg>
  </span>
{/if}

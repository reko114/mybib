<script lang="ts">
  import { t } from '#lib/i18n';

  let { count }: { count: number } = $props();

  const LIMIT = 50;
  const MINUTES_PER_ITEM = 5; // TICK_SECONDS in backend/app/prices.py
  const hours = $derived(Math.ceil((count * MINUTES_PER_ITEM) / 60));
</script>

{#if count >= LIMIT}
  <div class="banner banner-info" role="status">{$t('prices.manyItems', { count, hours })}</div>
{/if}

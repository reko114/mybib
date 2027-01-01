<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import { api } from '#lib/api';
  import Cover from '#lib/Cover.svelte';
  import ItemForm from '#lib/ItemForm.svelte';
  import PriceLoadWarning from '#lib/PriceLoadWarning.svelte';
  import { t } from '#lib/i18n';
  import type {
    AppSettings,
    CsvImportResult,
    Item,
    ItemInput,
    ItemStatus,
    MediaType
  } from '#lib/types';

  const tr = (key: string, vars?: Record<string, string | number>) => get(t)(key, vars);

  let items = $state<Item[]>([]);
  let checkedItems = $state(0);
  let loading = $state(true);
  let error = $state('');
  let listError = $state('');
  let request: AbortController | undefined;
  let searchTimer: ReturnType<typeof setTimeout> | undefined;
  let q = $state('');
  let statusFilter = $state('');
  let mediaTypeFilter = $state('');
  let includeArchived = $state(false);
  let mode = $state<'list' | 'add' | 'import'>('list');
  let saving = $state(false);
  let formKey = $state(0);

  let importFile = $state<File | null>(null);
  let importing = $state(false);
  let importError = $state('');
  let importResult = $state<CsvImportResult | null>(null);

  const mediaTypes: MediaType[] = [
    'book',
    'dvd',
    'bluray',
    'cd',
    'game',
    'manga',
    'map',
    'other'
  ];
  const statuses: ItemStatus[] = [
    'owned',
    'wishlist',
    'forsale',
    'sold',
    'lent',
    'disposed'
  ];
  const archiveFilterLocked = $derived(statusFilter === 'sold' || statusFilter === 'disposed');

  async function loadItems() {
    clearTimeout(searchTimer);
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    loading = true;
    listError = '';
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    if (mediaTypeFilter) params.set('media_type', mediaTypeFilter);
    if (includeArchived || archiveFilterLocked) params.set('include_archived', 'true');
    try {
      const result = await api<Item[]>(`/items?${params.toString()}`, { signal });
      if (!signal.aborted) items = result;
    } catch (err) {
      if (!signal.aborted) listError = err instanceof Error ? err.message : tr('common.error');
    } finally {
      if (!signal.aborted) loading = false;
    }
  }

  async function loadCheckedItems() {
    try {
      checkedItems = (await api<AppSettings>('/settings')).price_check_items;
    } catch {
      // Only a hint: the list reports its own errors.
    }
  }

  function search(value: string) {
    q = value;
    request?.abort();
    clearTimeout(searchTimer);
    loading = true;
    listError = '';
    searchTimer = setTimeout(loadItems, 250);
  }

  onMount(() => {
    void loadItems();
    void loadCheckedItems();
    return () => {
      clearTimeout(searchTimer);
      request?.abort();
    };
  });

  async function createItem(input: ItemInput) {
    saving = true;
    error = '';
    try {
      await api<Item>('/items', { method: 'POST', body: JSON.stringify(input) });
      mode = 'list';
      formKey += 1;
      void loadCheckedItems();
      await loadItems();
    } catch (err) {
      error = err instanceof Error ? err.message : tr('common.error');
    } finally {
      saving = false;
    }
  }

  function openAdd() {
    error = '';
    if (mode === 'add') {
      mode = 'list';
      return;
    }
    mode = 'add';
    formKey += 1;
  }

  function openImport() {
    error = '';
    if (mode === 'import') {
      mode = 'list';
      return;
    }
    mode = 'import';
    importError = '';
    importResult = null;
    importFile = null;
  }

  async function submitImport(event: SubmitEvent) {
    event.preventDefault();
    if (!importFile) return;
    const form = event.currentTarget as HTMLFormElement;
    importing = true;
    importError = '';
    importResult = null;
    const formData = new FormData();
    formData.append('file', importFile);
    try {
      importResult = await api<CsvImportResult>('/items/import/csv', {
        method: 'POST',
        body: formData
      });
      importFile = null;
      form.reset();
      void loadCheckedItems();
      await loadItems();
    } catch (err) {
      importError = err instanceof Error ? err.message : tr('common.error');
    } finally {
      importing = false;
    }
  }

  function downloadTemplate() {
    const header =
      'title;medienart;autor:in;verlag;jahr;isbn;zustand;status;kaufpreis;kaufdatum;standort;tags;herkunft;eigentümer:in;verkaufspreis;verkaufsdatum;käufer:in;rechnungsnummer';
    const example =
      'Der Hobbit;Buch;J.R.R. Tolkien;Klett-Cotta;2012;;Gebraucht;Besitz;12,50;15.03.2024;Regal 2;fantasy;Rebuy;Carina;;;;';
    const blob = new Blob([`\ufeff${header}\n${example}\n`], {
      type: 'text/csv;charset=utf-8'
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'mybib-import-template.csv';
    link.click();
    URL.revokeObjectURL(url);
  }
</script>

<svelte:head>
  <title>mybib – {$t('inventory.title')}</title>
</svelte:head>

<div class="page-header">
  <div>
    <h1>{$t('inventory.title')}</h1>
    <p class="page-subtitle">{$t('inventory.subtitle')}</p>
  </div>
  <div class="actions">
    {#if mode === 'list'}
      <span class="badge" role="status">
        {#if loading}
          {$t('common.loading')}
        {:else if !listError}
          {items.length === 1 ? $t('inventory.single') : $t('inventory.count', { count: items.length })}
        {/if}
      </span>
    {/if}
    <button class="btn" type="button" onclick={openImport} disabled={saving || importing}>
      {mode === 'import' ? $t('common.close') : $t('import.open')}
    </button>
    <button class="btn btn-primary" type="button" onclick={openAdd} disabled={saving || importing}>
      {mode === 'add' ? $t('common.close') : $t('inventory.addItem')}
    </button>
  </div>
</div>

{#if mode === 'add' && error}
  <div class="banner banner-error" role="alert">{error}</div>
{/if}

{#if mode === 'add'}
  <section class="card card-pad">
    <p class="field-hint" style="margin-bottom: 0.4rem;">
      <a
        href="/"
        onclick={(event) => {
          event.preventDefault();
          mode = 'list';
        }}>← {$t('item.backToList')}</a
      >
    </p>
    <div class="section-head">
      <h2>{$t('inventory.addItem')}</h2>
    </div>
    {#key formKey}
      <ItemForm submitLabel={$t('form.create')} busy={saving} onSubmit={createItem} />
    {/key}
  </section>
{:else if mode === 'import'}
  <section class="card card-pad">
    <p class="field-hint" style="margin-bottom: 0.4rem;">
      <a
        href="/"
        onclick={(event) => {
          event.preventDefault();
          mode = 'list';
        }}>← {$t('item.backToList')}</a
      >
    </p>
    <div class="section-head">
      <h2>{$t('import.title')}</h2>
    </div>
    <p class="field-hint">{$t('import.hint')}</p>

    <form onsubmit={submitImport} style="margin-top: 1rem;">
      <div class="field">
        <label for="csv-file">{$t('import.file')}</label>
        <input
          id="csv-file"
          class="input"
          type="file"
          accept=".csv,text/csv"
          disabled={importing}
          onchange={(event) => {
            importFile = event.currentTarget.files?.[0] ?? null;
          }}
        />
      </div>
      <div class="actions" style="margin-top: 0.9rem;">
        <button class="btn btn-primary" type="submit" disabled={!importFile || importing}>
          {#if importing}<span class="spinner" aria-hidden="true"></span>{/if}
          {$t('import.button')}
        </button>
        <button class="btn" type="button" onclick={downloadTemplate}>
          {$t('import.template')}
        </button>
      </div>
    </form>

    {#if importError}
      <div class="banner banner-error" role="alert" style="margin-top: 1rem;">{importError}</div>
    {/if}

    {#if importResult}
      <div
        class={`banner ${importResult.failed > 0 ? 'banner-info' : 'banner-success'}`}
        role="status"
        style="margin-top: 1rem;"
      >
        {$t('import.result', {
          imported: importResult.imported,
          failed: importResult.failed
        })}
      </div>
      {#if importResult.errors.length > 0}
        <h3 style="margin-top: 1rem;">{$t('import.errorsTitle')}</h3>
        <ul class="offer-list">
          {#each importResult.errors as itemError (itemError.row)}
            <li class="offer-item">
              <span>{$t('import.row', { row: itemError.row, message: itemError.message })}</span>
            </li>
          {/each}
        </ul>
      {/if}
    {/if}
  </section>
{:else}
  <PriceLoadWarning count={checkedItems} />
  <section class="card toolbar">
    <div class="field">
      <label for="search">{$t('inventory.searchPlaceholder')}</label>
      <input
        id="search"
        class="input"
        type="search"
        placeholder={$t('inventory.searchPlaceholder')}
        maxlength="200"
        value={q}
        oninput={(event) => search(event.currentTarget.value)}
      />
    </div>
    <div class="field">
      <label for="status-filter">{$t('inventory.statusFilter')}</label>
      <select
        id="status-filter"
        class="select"
        value={statusFilter}
        onchange={(event) => {
          statusFilter = event.currentTarget.value;
          void loadItems();
        }}
      >
        <option value="">{$t('common.all')}</option>
        {#each statuses as status}
          <option value={status}>{$t(`status.${status}`)}</option>
        {/each}
      </select>
    </div>
    <div class="field">
      <label for="type-filter">{$t('inventory.typeFilter')}</label>
      <select
        id="type-filter"
        class="select"
        value={mediaTypeFilter}
        onchange={(event) => {
          mediaTypeFilter = event.currentTarget.value;
          void loadItems();
        }}
      >
        <option value="">{$t('common.all')}</option>
        {#each mediaTypes as type}
          <option value={type}>{$t(`media.${type}`)}</option>
        {/each}
      </select>
    </div>
    <label class="checkbox-row toolbar-check">
      <input
        type="checkbox"
        checked={includeArchived || archiveFilterLocked}
        disabled={archiveFilterLocked}
        onchange={(event) => {
          includeArchived = event.currentTarget.checked;
          void loadItems();
        }}
      />
      <span>{$t('inventory.includeArchived')}</span>
    </label>
  </section>

  {#if listError}
    <div class="banner banner-error" role="alert">{listError}</div>
    <button class="btn" type="button" onclick={loadItems}>{$t('common.retry')}</button>
  {:else if loading && items.length === 0}
    <div class="empty-state">
      <span class="spinner" aria-hidden="true"></span>
      <p style="margin-top: 0.5rem;">{$t('common.loading')}</p>
    </div>
  {:else if items.length === 0}
    <div class="empty-state card">
      <h2>{q || statusFilter || mediaTypeFilter ? $t('inventory.noResults') : $t('inventory.empty')}</h2>
      {#if !q && !statusFilter && !mediaTypeFilter}
        <p>{$t('inventory.emptyHint')}</p>
      {/if}
    </div>
  {:else}
    <div class="card item-list" aria-busy={loading}>
      <div class="item-list-head">
        <span>{$t('list.cover')}</span>
        <span>{$t('list.type')}</span>
        <span>{$t('list.item')}</span>
        <span>{$t('list.identifier')}</span>
        <span>{$t('list.status')}</span>
        <span>{$t('list.location')}</span>
      </div>
      {#each items as item (item.id)}
        <a class="item-row" href={`/items/${item.id}`}>
          <span class="item-row-cover">
            <Cover {item} size="thumb" />
          </span>
          <span class="item-row-type">
            <span class="badge badge-type">{$t(`media.${item.media_type}`)}</span>
          </span>
          <span class="item-row-main">
            <span class="item-title">{item.title}</span>
            {#if item.creator}
              <span class="item-sub">{item.creator}</span>
            {/if}
          </span>
          <span class="mono item-row-id">{item.identifier || '—'}</span>
          <span class="item-row-status">
            <span class={`badge badge-${item.status}`}>{$t(`status.${item.status}`)}</span>
          </span>
          <span class="item-row-loc item-sub">
            {item.location || (item.year ?? '—')}
          </span>
        </a>
      {/each}
    </div>
  {/if}
{/if}

<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { get } from 'svelte/store';
  import { api, ApiError } from './api';
  import IsbnScanner from './IsbnScanner.svelte';
  import { t } from './i18n';
  import type {
    IsbnLookupResponse,
    ItemInput,
    MediaType,
    ItemStatus,
    SuggestionsResponse
  } from './types';

  let {
    initial = {},
    submitLabel,
    busy = false,
    onSubmit
  }: {
    initial?: Partial<ItemInput>;
    submitLabel: string;
    busy?: boolean;
    onSubmit: (input: ItemInput) => Promise<void> | void;
  } = $props();

  interface FormState {
    media_type: MediaType;
    title: string;
    creator: string;
    publisher: string;
    year: string;
    identifier: string;
    edition: string;
    condition: string;
    status: ItemStatus;
    purchase_price: string;
    purchase_date: string;
    location: string;
    notes: string;
    tags: string;
    source: string;
    owner: string;
    sale_price: string;
    sale_date: string;
    buyer: string;
    invoice_number: string;
  }

  const tr = (key: string, vars?: Record<string, string | number>) => get(t)(key, vars);

  const form = $state<FormState>(
    untrack(() => ({
      media_type: initial.media_type ?? 'book',
      title: initial.title ?? '',
      creator: initial.creator ?? '',
      publisher: initial.publisher ?? '',
      year: initial.year != null ? String(initial.year) : '',
      identifier: initial.identifier ?? '',
      edition: initial.edition ?? '',
      condition: initial.condition ?? 'used',
      status: initial.status ?? 'owned',
      purchase_price: initial.purchase_price != null ? String(initial.purchase_price) : '',
      purchase_date: initial.purchase_date ?? '',
      location: initial.location ?? '',
      notes: initial.notes ?? '',
      tags: initial.tags ?? '',
      source: initial.source ?? '',
      owner: initial.owner ?? '',
      sale_price: initial.sale_price != null ? String(initial.sale_price) : '',
      sale_date: initial.sale_date ?? '',
      buyer: initial.buyer ?? '',
      invoice_number: initial.invoice_number ?? ''
    }))
  );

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
  const conditions = ['used', 'like_new', 'new', 'damaged'];

  let suggestions = $state<SuggestionsResponse>({ source: [], owner: [] });

  onMount(async () => {
    try {
      suggestions = await api<SuggestionsResponse>('/items/suggestions');
    } catch {
      // suggestions are optional
    }
  });

  let showScanner = $state(false);
  let lookupBusy = $state(false);
  let lookupMessage = $state('');
  let lookupError = $state('');

  async function lookupMetadata(rawIdentifier?: string) {
    const identifier = (rawIdentifier ?? form.identifier).trim();
    lookupMessage = '';
    lookupError = '';
    if (!identifier) {
      lookupError = tr('lookup.needIdentifier');
      return;
    }
    lookupBusy = true;
    try {
      const meta = await api<IsbnLookupResponse>(
        `/metadata/isbn/${encodeURIComponent(identifier)}`
      );
      form.identifier = meta.identifier || identifier;
      if (meta.title) form.title = meta.title;
      if (meta.creator) form.creator = meta.creator;
      if (meta.publisher) form.publisher = meta.publisher;
      if (meta.year != null) form.year = String(meta.year);
      if (meta.media_type) form.media_type = meta.media_type;
      lookupMessage = tr('lookup.found', { source: meta.source });
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        lookupError = tr('lookup.notFound');
      } else if (err instanceof ApiError && err.status === 400) {
        lookupError = tr('lookup.invalid');
      } else {
        lookupError = err instanceof Error ? err.message : tr('common.error');
      }
    } finally {
      lookupBusy = false;
    }
  }

  async function handleDetected(value: string) {
    form.identifier = value;
    showScanner = false;
    await lookupMetadata(value);
  }

  async function handleSubmit(event: SubmitEvent) {
    event.preventDefault();
    const yearText = form.year.trim();
    const priceText = form.purchase_price.trim();
    const salePriceText = form.sale_price.trim();
    const payload: ItemInput = {
      media_type: form.media_type,
      title: form.title.trim(),
      creator: form.creator.trim(),
      publisher: form.publisher.trim(),
      year: yearText ? Number(yearText) : null,
      identifier: form.identifier.trim(),
      edition: form.edition.trim(),
      condition: form.condition,
      status: form.status,
      purchase_price: priceText ? Number(priceText) : null,
      purchase_date: form.purchase_date || null,
      location: form.location.trim(),
      notes: form.notes.trim(),
      tags: form.tags.trim(),
      source: form.source.trim(),
      owner: form.owner.trim(),
      sale_price: salePriceText ? Number(salePriceText) : null,
      sale_date: form.sale_date || null,
      buyer: form.buyer.trim(),
      invoice_number: form.invoice_number.trim()
    };
    await onSubmit(payload);
  }
</script>

<form onsubmit={handleSubmit}>
  <div class="form-grid">
    <div class="field">
      <label for="media_type">{tr('form.mediaType')}</label>
      <select id="media_type" class="select" bind:value={form.media_type}>
        {#each mediaTypes as type}
          <option value={type}>{tr(`media.${type}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field">
      <label for="status">{tr('form.status')}</label>
      <select id="status" class="select" bind:value={form.status}>
        {#each statuses as status}
          <option value={status}>{tr(`status.${status}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field span-2">
      <label for="title">{tr('form.title')} *</label>
      <input
        id="title"
        class="input"
        required
        maxlength="500"
        placeholder={tr('form.titlePlaceholder')}
        bind:value={form.title}
      />
    </div>

    <div class="field">
      <label for="creator">{tr('form.creator')}</label>
      <input
        id="creator"
        class="input"
        maxlength="300"
        placeholder={tr('form.creatorPlaceholder')}
        bind:value={form.creator}
      />
    </div>

    <div class="field">
      <label for="publisher">{tr('form.publisher')}</label>
      <input id="publisher" class="input" maxlength="300" bind:value={form.publisher} />
    </div>

    <div class="field">
      <label for="source">{tr('form.source')}</label>
      <input
        id="source"
        class="input"
        list="source-suggestions"
        maxlength="200"
        placeholder={tr('form.sourcePlaceholder')}
        bind:value={form.source}
      />
      <datalist id="source-suggestions">
        {#each suggestions.source as value}
          <option value={value}></option>
        {/each}
      </datalist>
    </div>

    <div class="field">
      <label for="owner">{tr('form.owner')}</label>
      <input
        id="owner"
        class="input"
        list="owner-suggestions"
        maxlength="200"
        placeholder={tr('form.ownerPlaceholder')}
        bind:value={form.owner}
      />
      <datalist id="owner-suggestions">
        {#each suggestions.owner as value}
          <option value={value}></option>
        {/each}
      </datalist>
    </div>

    <div class="field span-2">
      <label for="identifier">{tr('form.identifier')}</label>
      <input
        id="identifier"
        class="input"
        maxlength="64"
        placeholder={tr('form.identifierPlaceholder')}
        bind:value={form.identifier}
      />
      <div class="inline-actions">
        <button
          class="btn btn-sm"
          type="button"
          onclick={() => (showScanner = !showScanner)}
        >
          {showScanner ? tr('common.close') : tr('scan.open')}
        </button>
        <button
          class="btn btn-sm"
          type="button"
          onclick={() => lookupMetadata()}
          disabled={lookupBusy}
        >
          {#if lookupBusy}<span class="spinner" aria-hidden="true"></span>{/if}
          {lookupBusy ? tr('lookup.busy') : tr('lookup.search')}
        </button>
      </div>
      {#if lookupMessage}
        <p class="lookup-message" role="status">{lookupMessage}</p>
      {/if}
      {#if lookupError}
        <p class="lookup-error" role="alert">{lookupError}</p>
      {/if}
      <p class="field-hint">{tr('form.identifierHint')}</p>
      {#if showScanner}
        <IsbnScanner onDetected={handleDetected} />
      {/if}
    </div>

    <div class="field">
      <label for="year">{tr('form.year')}</label>
      <input id="year" class="input" type="number" min="0" max="3000" bind:value={form.year} />
    </div>

    <div class="field">
      <label for="edition">{tr('form.edition')}</label>
      <input id="edition" class="input" maxlength="120" bind:value={form.edition} />
    </div>

    <div class="field">
      <label for="condition">{tr('form.condition')}</label>
      <select id="condition" class="select" bind:value={form.condition}>
        {#each conditions as condition}
          <option value={condition}>{tr(`condition.${condition}`)}</option>
        {/each}
      </select>
    </div>

    <div class="field">
      <label for="purchase_price">{tr('form.purchasePrice')}</label>
      <input
        id="purchase_price"
        class="input"
        type="number"
        min="0"
        step="0.01"
        bind:value={form.purchase_price}
      />
    </div>

    <div class="field">
      <label for="purchase_date">{tr('form.purchaseDate')}</label>
      <input id="purchase_date" class="input" type="date" bind:value={form.purchase_date} />
    </div>

    {#if form.status === 'sold'}
      <div class="span-2 sale-section-head">
        <h3>{tr('form.saleSection')}</h3>
      </div>
      <div class="field">
        <label for="sale_price">{tr('form.salePrice')}</label>
        <input
          id="sale_price"
          class="input"
          type="number"
          min="0"
          step="0.01"
          bind:value={form.sale_price}
        />
      </div>
      <div class="field">
        <label for="sale_date">{tr('form.saleDate')}</label>
        <input id="sale_date" class="input" type="date" bind:value={form.sale_date} />
      </div>
      <div class="field">
        <label for="buyer">{tr('form.buyer')}</label>
        <input
          id="buyer"
          class="input"
          maxlength="200"
          placeholder={tr('form.buyerPlaceholder')}
          bind:value={form.buyer}
        />
      </div>
      <div class="field">
        <label for="invoice_number">{tr('form.invoiceNumber')}</label>
        <input
          id="invoice_number"
          class="input"
          maxlength="120"
          bind:value={form.invoice_number}
        />
      </div>
    {/if}

    <div class="field">
      <label for="location">{tr('form.location')}</label>
      <input
        id="location"
        class="input"
        maxlength="200"
        placeholder={tr('form.locationPlaceholder')}
        bind:value={form.location}
      />
    </div>

    <div class="field">
      <label for="tags">{tr('form.tags')}</label>
      <input
        id="tags"
        class="input"
        maxlength="300"
        placeholder={tr('form.tagsPlaceholder')}
        bind:value={form.tags}
      />
    </div>

    <div class="field span-2">
      <label for="notes">{tr('form.notes')}</label>
      <textarea id="notes" class="textarea" bind:value={form.notes}></textarea>
    </div>
  </div>

  <div class="actions" style="margin-top: 1rem; justify-content: flex-end;">
    <button class="btn btn-primary" type="submit" disabled={busy}>
      {#if busy}<span class="spinner" aria-hidden="true"></span>{/if}
      {submitLabel}
    </button>
  </div>
</form>

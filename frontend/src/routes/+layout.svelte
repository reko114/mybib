<script lang="ts">
  import '../app.css';
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { authState, loadAuth, logout } from '#lib/auth.svelte';
  import { lang, setLang, t } from '#lib/i18n';

  let { children } = $props();
  let loggingOut = $state(false);
  let logoutFailed = $state(false);

  onMount(() => {
    void loadAuth();
  });

  $effect(() => {
    if (!authState.loaded) return;
    const path = page.url.pathname;
    if (!authState.authenticated && path !== '/login') {
      void goto('/login', { replaceState: true });
    } else if (authState.authenticated && path === '/login') {
      void goto('/', { replaceState: true });
    }
  });

  async function handleLogout() {
    loggingOut = true;
    logoutFailed = false;
    try {
      await logout();
    } catch {
      logoutFailed = true;
    } finally {
      loggingOut = false;
    }
  }

  const path = $derived(page.url.pathname);
</script>

<svelte:head>
  <title>mybib – {$t('app.tagline')}</title>
</svelte:head>

<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href={authState.authenticated ? '/' : '/login'}>
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
          <path d="M5 4h9a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Z" />
          <path d="M5 17a3 3 0 0 1 3-3h9" />
        </svg>
      </span>
      <span>{$t('app.name')}</span>
    </a>

    {#if authState.authenticated}
      <nav class="nav" aria-label="Main">
        <a class={path === '/' ? 'active' : ''} href="/">{$t('nav.inventory')}</a>
        <a class={path === '/momox' ? 'active' : ''} href="/momox">{$t('nav.momox')}</a>
        <a class={path === '/settings' ? 'active' : ''} href="/settings">
          {$t('nav.settings')}
        </a>
      </nav>
    {/if}

    <div class="topbar-actions">
      <div class="lang-toggle" role="group" aria-label={$t('nav.language')}>
        <button
          type="button"
          class={$lang === 'de' ? 'active' : ''}
          onclick={() => setLang('de')}
          aria-pressed={$lang === 'de'}>DE</button
        >
        <button
          type="button"
          class={$lang === 'en' ? 'active' : ''}
          onclick={() => setLang('en')}
          aria-pressed={$lang === 'en'}>EN</button
        >
      </div>
      {#if authState.authenticated}
        <button class="btn btn-ghost btn-sm" type="button" disabled={loggingOut} onclick={handleLogout}>
          {$t('nav.logout')}
        </button>
      {/if}
    </div>
  </div>
</header>

<main class="container">
  {#if logoutFailed}
    <div class="banner banner-error" role="alert">{$t('error.logout')}</div>
  {/if}
  {#if authState.loaded && (authState.authenticated || path === '/login')}
    {@render children()}
  {:else}
    <div class="empty-state">
      <span class="spinner" aria-hidden="true"></span>
    </div>
  {/if}
</main>

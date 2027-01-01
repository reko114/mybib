<script lang="ts">
  import { onDestroy, tick } from 'svelte';
  import { get } from 'svelte/store';
  import type { IScannerControls } from '@zxing/browser';
  import type { DecodeHintType } from '@zxing/library';
  import { t } from './i18n';

  let { onDetected }: { onDetected: (value: string) => void } = $props();
  const tr = (key: string) => get(t)(key);

  let videoEl = $state<HTMLVideoElement | undefined>(undefined);
  let scanning = $state(false);
  let error = $state('');
  let controls: IScannerControls | null = null;
  let handled = false;

  function cleanup() {
    if (controls) {
      controls.stop();
      controls = null;
    }
    if (videoEl && videoEl.srcObject instanceof MediaStream) {
      videoEl.srcObject.getTracks().forEach((track) => track.stop());
      videoEl.srcObject = null;
    }
  }

  function stop() {
    cleanup();
    scanning = false;
  }

  async function start() {
    error = '';
    if (!window.isSecureContext) {
      error = tr('scan.insecure');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      error = tr('scan.unsupported');
      return;
    }

    scanning = true;
    handled = false;
    await tick();
    if (!videoEl) {
      scanning = false;
      return;
    }

    try {
      const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
        import('@zxing/browser'),
        import('@zxing/library')
      ]);
      const hints = new Map<DecodeHintType, unknown>();
      hints.set(DecodeHintType.POSSIBLE_FORMATS, [
        BarcodeFormat.EAN_13,
        BarcodeFormat.EAN_8,
        BarcodeFormat.UPC_A,
        BarcodeFormat.UPC_E
      ]);
      const reader = new BrowserMultiFormatReader(hints);
      const started = await reader.decodeFromConstraints(
        { video: { facingMode: { ideal: 'environment' } }, audio: false },
        videoEl,
        (result, _error, ctrl) => {
          if (result && !handled) {
            handled = true;
            ctrl.stop();
            scanning = false;
            controls = null;
            const value = result.getText().replace(/[^0-9Xx]/g, '').toUpperCase();
            onDetected(value || result.getText());
          }
        }
      );
      if (scanning) {
        controls = started;
      } else {
        started.stop();
      }
    } catch (err) {
      cleanup();
      scanning = false;
      const name = err instanceof Error ? err.name : '';
      if (name === 'NotAllowedError' || name === 'NotFoundError' || name === 'NotReadableError') {
        error = tr('scan.permission');
      } else {
        error = `${tr('scan.error')} ${err instanceof Error ? err.message : ''}`.trim();
      }
    }
  }

  onDestroy(cleanup);
</script>

<div class="scanner">
  <div class="section-head">
    <h3>{$t('scan.title')}</h3>
    {#if scanning}
      <button class="btn btn-sm" type="button" onclick={stop}>{$t('scan.stop')}</button>
    {/if}
  </div>

  {#if error}
    <div class="banner banner-error" role="alert">{error}</div>
  {/if}

  <div class={scanning ? 'scanner-video-wrap active' : 'scanner-video-wrap'}>
    <!-- svelte-ignore a11y_media_has_caption -->
    <video bind:this={videoEl} class="scanner-video" playsinline muted></video>
    {#if scanning}<div class="scanner-frame" aria-hidden="true"></div>{/if}
  </div>

  {#if !scanning}
    <button class="btn btn-primary" type="button" onclick={start}>{$t('scan.start')}</button>
  {/if}

  <p class="field-hint" style="margin-top: 0.5rem;">{$t('scan.hint')}</p>
</div>

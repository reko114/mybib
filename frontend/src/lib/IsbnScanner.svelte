<script lang="ts">
  import { onDestroy, tick } from 'svelte';
  import { get } from 'svelte/store';
  import type { IScannerControls } from '@zxing/browser';
  import type { DecodeHintType } from '@zxing/library';
  import { t } from './i18n';
  import { expandUpcE } from './barcode';

  let { onDetected }: { onDetected: (value: string) => void } = $props();
  const tr = (key: string) => get(t)(key);

  let videoEl = $state<HTMLVideoElement | undefined>(undefined);
  let scanning = $state(false);
  let error = $state('');
  let controls: IScannerControls | null = null;
  let session = $state(0);

  function cleanup() {
    session++;
    if (controls) {
      controls.stop();
      controls = null;
    }
    if (videoEl?.srcObject && videoEl.srcObject instanceof MediaStream) {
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
    const current = ++session;
    await tick();
    if (current !== session) return;
    if (!videoEl) {
      scanning = false;
      return;
    }

    try {
      const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
        import('@zxing/browser'),
        import('@zxing/library')
      ]);
      if (current !== session) return;
      const hints = new Map<DecodeHintType, unknown>();
      hints.set(DecodeHintType.POSSIBLE_FORMATS, [
        BarcodeFormat.EAN_13,
        BarcodeFormat.EAN_8,
        BarcodeFormat.UPC_A,
        BarcodeFormat.UPC_E
      ]);
      const reader = new BrowserMultiFormatReader(hints);
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } }, audio: false
      });
      if (current !== session) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const started = await reader.decodeFromStream(
        stream,
        videoEl,
        (result, _error, ctrl) => {
          if (result && current === session) {
            controls = ctrl;
            stop();
            const value = result.getText();
            onDetected(result.getBarcodeFormat() === BarcodeFormat.UPC_E ? expandUpcE(value) : value);
          }
        }
      );
      if (current === session) {
        controls = started;
      } else {
        started.stop();
      }
    } catch (err) {
      if (current !== session) return;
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
    {#key session}
      <!-- svelte-ignore a11y_media_has_caption -->
      <video bind:this={videoEl} class="scanner-video" playsinline muted></video>
    {/key}
    {#if scanning}<div class="scanner-frame" aria-hidden="true"></div>{/if}
  </div>

  {#if !scanning}
    <button class="btn btn-primary" type="button" onclick={start}>{$t('scan.start')}</button>
  {/if}

  <p class="field-hint" style="margin-top: 0.5rem;">{$t('scan.hint')}</p>
</div>

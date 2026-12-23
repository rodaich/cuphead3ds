// Channel zero streams music. Other channels reuse preloaded mono clips.
static void *pcm[34];
static unsigned samples[34];
static ndspWaveBuf voices[10];
static bool ready;
static void releaseBank(void) {
  ready = false;
  for (int i = 0; i < 34; i++) {
    if (pcm[i])
      linearFree(pcm[i]);
    pcm[i] = NULL;
  }
}
static bool loadBank(void) {
  FILE *f = fopen("romfs:/sounds.bin", "rb");
  if (!f)
    return false;
  unsigned n = 0;
  bool ok = fread(&n, 4, 1, f) == 1 && n == 34;
  for (unsigned i = 0; i < 34 && ok; i++) {
    unsigned bytes;
    ok = fread(&bytes, 4, 1, f) == 1 && bytes && !(bytes & 1) && bytes < 400000;
    if (!ok)
      break;
    samples[i] = bytes / 2;
    pcm[i] = linearAlloc(bytes);
    ok = pcm[i] && fread(pcm[i], 1, bytes, f) == bytes;
    if (ok)
      DSP_FlushDataCache(pcm[i], bytes);
  }
  fclose(f);
  if (!ok) {
    releaseBank();
    return false;
  }
  for (int c = 1; c <= 10; c++) {
    ndspChnSetRate(c, 22050);
    ndspChnSetFormat(c, NDSP_FORMAT_MONO_PCM16);
  }
  return ready = true;
}
static void effect(int id) {
  if (!ready || !vol || id < 0 || id >= 34)
    return;
  for (int i = 0; i < 10; i++) {
    ndspWaveBuf *w = &voices[i];
    if (w->status != NDSP_WBUF_DONE && w->status != NDSP_WBUF_FREE)
      continue;
    *w = (ndspWaveBuf){0};
    w->data_vaddr = pcm[id];
    w->nsamples = samples[id];
    float gain = vol * (id == 12 ? .040f : id == 11 ? .085f : .16f);
    float mix[12] = {gain, gain};
    ndspChnSetMix(i + 1, mix);
    ndspChnWaveBufAdd(i + 1, w);
    return;
  }
}

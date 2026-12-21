import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { applyDocumentDirection, getUiLang, t } from './i18n';

// The test runner has no DOM: stub just enough of it.
function fakeStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
    clear: () => m.clear(),
  };
}

beforeEach(() => {
  vi.stubGlobal('localStorage', fakeStorage());
  const classes = new Set<string>();
  vi.stubGlobal('document', {
    documentElement: {
      lang: '',
      dir: '',
      classList: { toggle: (c: string, on: boolean) => (on ? classes.add(c) : classes.delete(c)) },
    },
  });
});

afterEach(() => vi.unstubAllGlobals());

describe('i18n', () => {
  it('defaults to Arabic', () => {
    expect(getUiLang()).toBe('ar');
    expect(t('nav.chat')).toBe('الدردشة');
  });

  it('falls back to English, then to the key itself', () => {
    localStorage.setItem('ultron.uiLang', 'en');
    expect(t('nav.chat')).toBe('Chat');
    expect(t('no.such.key')).toBe('no.such.key');
  });

  it('interpolates variables', () => {
    expect(t('sidebar.minutesAgo', { n: 5 })).toBe('منذ 5 د');
  });

  it('flips the document to right-to-left for Arabic', () => {
    applyDocumentDirection('ar');
    expect(document.documentElement.dir).toBe('rtl');
    expect(document.documentElement.lang).toBe('ar');
    applyDocumentDirection('en');
    expect(document.documentElement.dir).toBe('ltr');
  });
});

describe('tx / txf (text-keyed translations)', () => {
  it('returns Arabic when the UI language is Arabic and English otherwise', async () => {
    const { tx, txf } = await import('./i18n');
    vi.stubGlobal('localStorage', { getItem: () => 'ar' });
    expect(tx('Cancel')).toBe('إلغاء');
    expect(tx('No translation for this sentence')).toBe('No translation for this sentence');
    expect(txf('Last run {when}', { when: '10:00' })).toBe('آخر تشغيل 10:00');
    vi.stubGlobal('localStorage', { getItem: () => 'en' });
    expect(tx('Cancel')).toBe('Cancel');
    expect(txf('Last run {when}', { when: '10:00' })).toBe('Last run 10:00');
    vi.unstubAllGlobals();
  });
});

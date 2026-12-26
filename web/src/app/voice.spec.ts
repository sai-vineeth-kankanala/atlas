import { Voice } from './voice';

describe('Voice', () => {
  const said: string[] = [];

  function install(voices: { name: string; lang: string; localService: boolean }[]) {
    said.length = 0;
    vi.stubGlobal('SpeechSynthesisUtterance', class {
      voice?: { name: string };
      onend?: () => void;
      constructor(readonly text: string) {}
    });
    vi.stubGlobal('speechSynthesis', {
      getVoices: () => voices,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      cancel: () => undefined,
      speak: (u: { text: string; voice: { name: string }; onend: () => void }) => {
        said.push(`${u.voice.name}: ${u.text}`);
        u.onend();
      },
    });
  }

  afterEach(() => vi.unstubAllGlobals());

  it('uses the voice installed on this computer', async () => {
    install([
      { name: 'Cloud', lang: 'en-US', localService: false },
      { name: 'Local', lang: 'en-US', localService: true },
    ]);
    expect(await new Voice().speak('Hello')).toBe(true);
    expect(said).toEqual(['Local: Hello']);
  });

  it('never sends an answer to an online voice', async () => {
    install([{ name: 'Cloud', lang: 'en-US', localService: false }]);
    expect(await new Voice().speak('Your rent is due')).toBe(false);
    expect(said).toEqual([]);
  });

  it('stays quiet if it was stopped before it began', async () => {
    install([{ name: 'Local', lang: 'en-US', localService: true }]);
    const voice = new Voice();
    const speaking = voice.speak('Hello');
    voice.stopSpeaking();
    expect(await speaking).toBe(true);
    expect(said).toEqual([]);
  });
});

// Pure audio helpers: silence detection and 16 kHz mono 16-bit WAV encoding.

export const WAV_RATE = 16_000;
/** The API accepts at most 30 s, so recording stops there however loud it still is. */
export const MAX_RECORDING_MS = 30_000;
/** Audio kept from before speech was detected, so the first syllable is not clipped. */
export const PRE_ROLL_MS = 500;

const CALIBRATION_MS = 250;
const MIN_LEVEL = 0.015;
const MIN_SPEECH_MS = 150;
const END_SILENCE_MS = 650;
/** Addresses and digits are said with pauses, so wait a little longer for those. */
export const LONG_SILENCE_MS = 1_050;

export type VoiceEvent = "waiting" | "speaking" | "end" | "limit" | "timeout";

/** Decides, block by block, when someone starts and stops talking. */
export class SilenceDetector {
  heardSpeech = false;
  speechStartMs = 0;
  private elapsed = 0;
  private loud = 0;
  private quiet = 0;
  private floor = Number.POSITIVE_INFINITY;

  private readonly noSpeechMs: number;
  private readonly endSilenceMs: number;

  /** `alreadySpeaking`: the speaker cut in, so there is no room noise to calibrate and no wait for speech. */
  constructor(noSpeechMs: number, alreadySpeaking = false, endSilenceMs = END_SILENCE_MS) {
    this.noSpeechMs = noSpeechMs;
    this.endSilenceMs = endSilenceMs;
    if (alreadySpeaking) {
      this.heardSpeech = true;
      this.elapsed = CALIBRATION_MS;
      this.floor = 0;
    }
  }

  push(level: number, durationMs: number): VoiceEvent {
    this.elapsed += durationMs;
    if (this.elapsed >= MAX_RECORDING_MS) return this.heardSpeech ? "limit" : "timeout";

    // The quietest early block approximates the room noise, even if speech starts at once.
    if (this.elapsed <= CALIBRATION_MS) this.floor = Math.min(this.floor, level, 0.03);
    const floor = Number.isFinite(this.floor) ? this.floor : 0;
    const isLoud = level >= Math.max(MIN_LEVEL, floor * 3);

    if (!this.heardSpeech) {
      this.loud = isLoud ? this.loud + durationMs : 0;
      if (this.loud >= MIN_SPEECH_MS) {
        this.heardSpeech = true;
        this.speechStartMs = this.elapsed - this.loud;
        return "speaking";
      }
      return this.elapsed >= this.noSpeechMs ? "timeout" : "waiting";
    }

    this.quiet = isLoud ? 0 : this.quiet + durationMs;
    return this.quiet >= this.endSilenceMs ? "end" : "speaking";
  }
}

const ECHO_CALIBRATION_MS = 350;
const BARGE_MIN_LEVEL = 0.03;
const BARGE_SPEECH_MS = 120;

/**
 * Decides whether someone is talking over the assistant. The assistant's own voice may reach the microphone,
 * so the first moments of playback set an echo level that speech has to clearly exceed, for longer.
 */
export class BargeInDetector {
  private elapsed = 0;
  private echo = 0;
  private loud = 0;

  /** Playback has just begun: measure the echo from here. */
  restart(): void {
    this.elapsed = 0;
    this.echo = 0;
    this.loud = 0;
  }

  push(level: number, durationMs: number): boolean {
    this.elapsed += durationMs;
    if (this.elapsed <= ECHO_CALIBRATION_MS) {
      this.echo = Math.max(this.echo, level);
      return false;
    }
    if (level >= Math.max(BARGE_MIN_LEVEL, this.echo * 1.8)) {
      this.loud += durationMs;
    } else {
      this.loud = Math.max(0, this.loud - durationMs);
      this.echo = Math.max(this.echo * 0.999, level);
    }
    return this.loud >= BARGE_SPEECH_MS;
  }
}

const words = (text: string) =>
  text
    .normalize("NFC")
    .toLowerCase()
    .replace(/['’]/g, "")
    .match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];

const POLITE = new Set(["please", "sir", "madam", "ji", "जी", "सर", "मॅडम"]);

const key = (text: string) =>
  words(text)
    .filter((word) => !POLITE.has(word))
    .filter((word, i, all) => word !== all[i - 1])
    .join(" ");

// The replies the server reads as a decision (api/app/intents.py). Several are also part of a spoken question.
const DECISIONS = [
  // yes
  "yes", "yeah", "yep", "yes correct", "yes it is", "yes it's correct", "yes it is correct", "yes that's correct",
  "yes that is correct", "yes all correct", "yes everything is correct", "correct", "that's correct",
  "that is correct", "it's correct", "it is correct", "all correct", "everything is correct", "that's right",
  "that is right", "yes that's right", "confirm", "yes confirm", "confirm it", "yes confirm it", "i confirm",
  "yes i confirm", "haan", "ha", "han", "haa", "haan ji", "ji haan", "ho", "hoy", "haan sahi hai", "sahi hai",
  "barobar", "barobar aahe", "ho barobar aahe",
  "हाँ", "हां", "हा", "जी हाँ", "जी हां", "हाँ जी", "हां जी", "हाँ सही है", "हां सही है", "सही है",
  "बिल्कुल सही", "बिल्कुल सही है", "सब सही है", "हाँ सब सही है", "हां सब सही है", "सब कुछ सही है",
  "पुष्टि करें", "पुष्टि करता हूँ", "पुष्टि करती हूँ", "हाँ पुष्टि करें", "हां पुष्टि करें", "हाँ बिल्कुल",
  "हो", "होय", "हो बरोबर", "हो बरोबर आहे", "होय बरोबर आहे", "बरोबर", "बरोबर आहे", "सर्व बरोबर आहे",
  "सगळं बरोबर आहे", "सगळे बरोबर आहे", "हो सर्व बरोबर आहे", "पुष्टी करा", "हो पुष्टी करा", "हो नक्की",
  // no
  "no", "nope", "no it is not", "not correct", "no not correct", "wrong", "it is wrong", "it's wrong",
  "that's wrong", "that is wrong", "not right", "incorrect", "nahi", "nahin", "nako", "nahi galat hai",
  "galat hai", "नहीं", "नही", "जी नहीं", "गलत", "गलत है", "सही नहीं", "सही नहीं है", "नहीं गलत है",
  "नाही", "नको", "चूक", "चूक आहे", "चुकीचे आहे", "चुकीचं आहे", "बरोबर नाही", "नाही बरोबर नाही",
  // later
  "later", "skip", "skip it", "skip for now", "not now", "i will do it later", "i'll do it later",
  "i will upload later", "i'll upload later", "i will upload it later", "i'll upload it later", "upload later",
  "do it later", "i don't have it", "i don't have it now", "baad mein", "baad me", "baad mein karunga",
  "nantar", "nantar karto", "बाद", "बाद में", "बाद में करूंगा", "बाद में करूँगा", "बाद में करूंगी",
  "बाद में भेजूंगा", "बाद में भेजूंगी", "अभी नहीं", "अभी मेरे पास नहीं है", "मेरे पास नहीं है", "रहने दो",
  "छोड़ दो", "नंतर", "नंतर करतो", "नंतर करते", "नंतर पाठवतो", "नंतर पाठवते", "आत्ता नाही", "आता नाही",
  "माझ्याकडे नाही", "माझ्याकडे आत्ता नाही", "राहू द्या",
];

// "first" and "second", in the ways the server accepts them.
const ORDINALS = [
  "first", "1st", "pehla", "pahla", "pehle", "pehli", "pahila", "pahili", "pahile",
  "पहला", "पहले", "पहली", "पहिला", "पहिले", "पहिली", "पहिलं", "पहिल्या",
  "second", "2nd", "dusra", "doosra", "dusre", "dusri", "dusara",
  "दूसरा", "दूसरे", "दूसरी", "दुसरा", "दुसरे", "दुसरी", "दुसरं", "दुसऱ्या",
];
const CHOICES = [
  "{o}", "the {o}", "{o} one", "the {o} one", "{o} option", "{o} one is correct", "the {o} one is correct",
  "the {o} one is right", "{o} is correct", "{o} वाला", "{o} वाली", "{o} वाले", "{o} wala", "{o} wali",
  "{o} सही है", "{o} वाला सही है", "{o} वाली सही है", "{o} बरोबर आहे", "{o} पर्याय", "{o} विकल्प",
];

const DECISION_KEYS = new Set(
  [
    ...DECISIONS,
    ...ORDINALS.flatMap((o) => CHOICES.map((choice) => choice.replace("{o}", o))),
    "number one", "number two", "option one", "option two",
  ].map(key),
);

/**
 * True when what was "heard" is really the assistant's own sentence coming back: three or more words in the same
 * order as in the prompt. A long fragment may differ by one word, as speech-to-text slips. Short replies and
 * decision answers are never treated as echo.
 */
export function isEcho(heard: string, prompt: string): boolean {
  const said = words(heard);
  if (said.length < 3 || DECISION_KEYS.has(key(heard))) return false;
  const spoken = words(prompt);
  const needed = said.length >= 6 ? said.length - 1 : said.length;
  for (let start = 0; start + needed <= spoken.length; start += 1) {
    if (said.filter((word, i) => spoken[start + i] === word).length >= needed) return true;
  }
  return false;
}

export function rms(samples: Float32Array): number {
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return samples.length ? Math.sqrt(sum / samples.length) : 0;
}

/** Averages each output window, which low-passes enough for speech recognition. */
export function resample(input: Float32Array, fromRate: number, toRate = WAV_RATE): Float32Array {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const output = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < output.length; i += 1) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.max(start + 1, Math.floor((i + 1) * ratio)));
    let sum = 0;
    for (let j = start; j < end; j += 1) sum += input[j];
    output[i] = sum / (end - start);
  }
  return output;
}

export function encodeWav(samples: Float32Array, rate = WAV_RATE): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i));
  };
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true); // format chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true); // bytes per second
  view.setUint16(32, 2, true); // bytes per frame
  view.setUint16(34, 16, true); // bits per sample
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => {
    const clipped = Math.max(-1, Math.min(1, sample));
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true);
  });
  return buffer;
}

/** Joins recorded blocks, trims the silence before speech and returns a WAV within the 30 s limit. */
export function toWav(blocks: Float32Array[], sampleRate: number, speechStartMs: number): ArrayBuffer {
  const joined = new Float32Array(blocks.reduce((total, block) => total + block.length, 0));
  let offset = 0;
  for (const block of blocks) {
    joined.set(block, offset);
    offset += block.length;
  }
  const from = Math.max(0, Math.floor(((speechStartMs - PRE_ROLL_MS) / 1000) * sampleRate));
  const samples = resample(joined.subarray(from), sampleRate);
  return encodeWav(samples.subarray(0, (MAX_RECORDING_MS / 1000) * WAV_RATE));
}

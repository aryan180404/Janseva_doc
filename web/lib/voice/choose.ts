// Pure matching for the voice start: which language, then which form. Anything ambiguous is null, which also
// protects against the assistant's own question (it names every choice) being heard back.
import type { Language } from "../types";

export type ServiceId = "income_certificate" | "domicile_certificate" | "ration_card";

/** The order the forms are spoken in, so "first", "second" and "third" refer to it. */
export const SERVICE_ORDER: ServiceId[] = ["income_certificate", "domicile_certificate", "ration_card"];

export const LANGUAGE_QUESTION: { language: Language; text: string }[] = [
  { language: "en", text: "Welcome to JanSeva. For English, say English." },
  { language: "hi", text: "हिंदी के लिए, हिंदी बोलिए।" },
  { language: "mr", text: "मराठीसाठी, मराठी म्हणा।" },
];

/** Said once the form is chosen, just before the message arrives. */
export const CLOSING_LINE: Record<Language, string> = {
  en: "Thank you. You will receive a message from us shortly. Open the link in it and we will fill the form together.",
  hi: "धन्यवाद। आपको अभी हमारा एक संदेश मिलेगा। उसमें दिया गया लिंक खोलिए, हम साथ मिलकर फ़ॉर्म भरेंगे।",
  mr: "धन्यवाद। तुम्हाला आत्ताच आमचा एक संदेश मिळेल। त्यातील लिंक उघडा, आपण एकत्र अर्ज भरू।",
};

export const SERVICE_QUESTION: Record<Language, string> = {
  en: "Great. Which form do you need? Income certificate, domicile certificate, or ration card?",
  hi: "बढ़िया। आपको कौन सा फ़ॉर्म चाहिए? Income certificate, domicile certificate, या ration card?",
  mr: "छान. तुम्हाला कोणता फॉर्म हवा आहे? Income certificate, domicile certificate, की ration card?",
};

/** Speech-to-text spells the same word several ways: drop the nukta and treat chandrabindu as anusvara. */
const fold = (text: string) =>
  text.normalize("NFD").replace(/़/g, "").replace(/ँ/g, "ं").normalize("NFC").toLowerCase();

const words = (text: string) => fold(text).match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];

/** `stems` may carry suffixes (मराठीत, रेशनकार्ड); `exact` words are too short to match as a prefix. */
interface Keywords {
  stems: string[];
  exact?: string[];
}

const LANGUAGE_WORDS: Record<Language, Keywords> = {
  en: {
    stems: ["english", "inglish", "angrez", "angrej", "इंग्लिश", "इंग्लीश", "अंग्रेज", "अंगरेज", "इंग्रज", "इंग्रेज", "انگریزی", "انگلش"],
  },
  hi: { stems: ["hindi", "हिंदी", "हिन्दी", "ہندی"] },
  mr: { stems: ["marathi", "मराठी", "مراٹھی"] },
};

const SERVICE_WORDS: Record<ServiceId, Keywords> = {
  income_certificate: { stems: ["income", "इनकम", "इन्कम", "उत्पन्न", "आमदनी"], exact: ["आय"] },
  domicile_certificate: {
    stems: ["domicil", "residen", "डोमिसा", "डोमासा", "डोमेसा", "अधिवास", "निवास", "रहिवास", "मूलनिवास"],
  },
  ration_card: { stems: ["ration", "राशन", "रेशन", "शिधा"] },
};

// First, second, third.
const ORDINAL_WORDS = [
  ["first", "1st", "1", "१", "प्रथम", "फर्स्ट", "पहला", "पहली", "पहले", "पहिला", "पहिली", "पहिले", "पहिलं", "pehla", "pahila"],
  ["second", "2nd", "2", "२", "सेकंड", "दूसरा", "दूसरी", "दूसरे", "दुसरा", "दुसरी", "दुसरे", "दुसरं", "dusra", "doosra"],
  ["third", "3rd", "3", "३", "थर्ड", "तीसरा", "तीसरी", "तीसरे", "तिसरा", "तिसरी", "तिसरे", "तिसरं", "teesra", "tisra"],
];
// "one", "two" and "three" count only after "number": "the second one" must not also mean the first.
const NUMBER_WORDS = ["number", "नंबर", "क्रमांक"].map(fold);
const CARDINALS = [["one", "एक"], ["two", "दो", "दोन"], ["three", "तीन"]].map((group) => group.map(fold));

function only<T>(found: T[]): T | null {
  return found.length === 1 ? found[0] : null;
}

/** Every choice that was named, in the order it was last said. */
function matching<K extends string>(said: string[], table: Record<K, Keywords>): K[] {
  const found: { id: K; at: number }[] = [];
  for (const id of Object.keys(table) as K[]) {
    const stems = table[id].stems.map(fold);
    const exact = (table[id].exact ?? []).map(fold);
    const at = said.findLastIndex((word) => exact.includes(word) || stems.some((stem) => word.startsWith(stem)));
    if (at >= 0) found.push({ id, at });
  }
  return found.sort((a, b) => a.at - b.at).map((entry) => entry.id);
}

/** Someone who cut in is heard after the assistant's own words, so the last choice named is theirs. */
const pick = <T>(named: T[], interrupted: boolean) => (interrupted ? (named.at(-1) ?? null) : only(named));

export function matchLanguage(heard: string, interrupted = false): Language | null {
  return pick(matching(words(heard), LANGUAGE_WORDS), interrupted);
}

export function matchService(heard: string, interrupted = false): ServiceId | null {
  const said = words(heard);
  const named = matching(said, SERVICE_WORDS);
  // A named form wins over a position; two named forms are unclear.
  if (named.length) return pick(named, interrupted);
  return only(
    SERVICE_ORDER.filter((_, position) => {
      const ordinals = ORDINAL_WORDS[position].map(fold);
      return said.some(
        (word, i) => ordinals.includes(word) || (CARDINALS[position].includes(word) && NUMBER_WORDS.includes(said[i - 1])),
      );
    }),
  );
}

import assert from "node:assert/strict";
import { test } from "node:test";
import { BargeInDetector, SilenceDetector, isEcho } from "./audio.ts";

const feed = (detector, level, ms) => {
  for (let t = 0; t < ms; t += 20) if (detector.push(level, 20)) return true;
  return false;
};

test("steady echo from the speakers does not interrupt", () => {
  const detector = new BargeInDetector();
  assert.equal(feed(detector, 0.05, 6000), false);
});

test("speech clearly louder than the echo interrupts", () => {
  const detector = new BargeInDetector();
  assert.equal(feed(detector, 0.05, 1500), false);
  assert.equal(feed(detector, 0.15, 500), true);
});

test("a short click does not interrupt", () => {
  const detector = new BargeInDetector();
  feed(detector, 0.002, 1000);
  assert.equal(feed(detector, 0.3, 100), false);
  assert.equal(feed(detector, 0.002, 1000), false);
});

test("the assistant's own sentence is recognised as echo, an answer is not", () => {
  const prompt = "Noted. What is your father's or husband's name?";
  assert.equal(isEcho("what is your father's", prompt), true);
  assert.equal(isEcho("Ramesh Sharma", prompt), false);
  assert.equal(isEcho("his name is Ramesh", prompt), false);
});

test("an interrupted recording ends after silence", () => {
  const detector = new SilenceDetector(8000, true);
  assert.equal(detector.heardSpeech, true);
  let event = "speaking";
  for (let t = 0; t < 2000 && event === "speaking"; t += 20) event = detector.push(0.001, 20);
  assert.equal(event, "end");
});

// Prompts as api/app/messages.py and stages.prompt word them.
const prompts = {
  review: [
    "Please check your details. Full name: Suresh Sharma. Address: 12 MG Road, Pune. Annual family income: 2,40,000 rupees. Documents received: Proof of residence, Photograph. Is everything correct? Say yes to confirm, or tell me what to change.",
    "कृपया अपनी जानकारी जाँच लें। पूरा नाम: सुरेश शर्मा। पता: 12 एमजी रोड, पुणे। मिले हुए दस्तावेज़: निवास प्रमाण, फ़ोटो। क्या सब सही है? पुष्टि के लिए हाँ कहिए, या बताइए क्या बदलना है।",
    "कृपया तुमची माहिती तपासा. पूर्ण नाव: सुरेश शर्मा. पत्ता: 12 एमजी रोड, पुणे. मिळालेली कागदपत्रे: रहिवासाचा पुरावा, छायाचित्र. सर्व बरोबर आहे का? पुष्टीसाठी हो म्हणा, किंवा काय बदलायचे ते सांगा.",
  ],
  documents: [
    "I still need your Proof of residence. Please add it now, or say later.",
    "अभी आपका यह दस्तावेज़ बाकी है: निवास प्रमाण। कृपया इसे अभी जोड़ें, या कहिए “बाद में”।",
    "अजून तुमचे हे कागदपत्र हवे आहे: रहिवासाचा पुरावा. कृपया ते आता जोडा, किंवा “नंतर” म्हणा.",
  ],
  conflict: [
    "Address has two different values. First: 12 MG Road, Pune. Second: 14 Station Road, Pune. Which is correct? Say first, second, or the correct value.",
    "पता: दो अलग जानकारी हैं। पहली: 12 एमजी रोड। दूसरी: 14 स्टेशन रोड। कौन सी सही है? पहला, दूसरा, या सही जानकारी बताइए।",
    "पत्ता: दोन वेगळ्या नोंदी आहेत. पहिली: 12 एमजी रोड. दुसरी: 14 स्टेशन रोड. कोणती बरोबर आहे? पहिला, दुसरा किंवा योग्य माहिती सांगा.",
  ],
};
const everyPrompt = Object.values(prompts).flat();

test("short answers and decisions are never echo", () => {
  const answers = [
    "yes", "Yes.", "no", "later", "skip", "first", "second", "हाँ", "हो", "होय", "नहीं", "नाही", "बाद में", "नंतर",
    "पहला", "दूसरा", "the first one", "the second one is correct", "yes that is correct", "yes yes yes",
    "सब सही है", "हाँ सब सही है", "सर्व बरोबर आहे", "हो सर्व बरोबर आहे", "बाद में करूंगा", "yes, please confirm it",
    "correct value", "सही है",
  ];
  for (const prompt of everyPrompt) {
    for (const answer of answers) assert.equal(isEcho(answer, prompt), false, `${answer} / ${prompt}`);
  }
});

test("real corrections that reuse the prompt's words are kept", () => {
  const [review, hindiReview] = prompts.review;
  assert.equal(isEcho("change the address to 14 MG Road", review), false);
  assert.equal(isEcho("full name Ramesh Sharma", review), false);
  assert.equal(isEcho("my address is wrong", review), false);
  assert.equal(isEcho("पता बदलना है", hindiReview), false);
});

test("a longer fragment of the prompt is still echo", () => {
  const cases = [
    [prompts.review[0], "say yes to confirm"],
    [prompts.review[0], "Is everything correct, say yes"],
    [prompts.review[0], "please check your detail Full name Suresh Sharma"],
    [prompts.review[1], "क्या सब सही है"],
    [prompts.review[1], "पुष्टि के लिए हाँ कहिए"],
    [prompts.review[2], "पुष्टीसाठी हो म्हणा"],
    [prompts.documents[0], "please add it now or say later"],
    [prompts.documents[1], "या कहिए बाद में"],
    [prompts.documents[2], "किंवा नंतर म्हणा"],
    [prompts.conflict[0], "which is correct say first"],
    [prompts.conflict[1], "पहला, दूसरा, या सही"],
    [prompts.conflict[2], "पहिला दुसरा किंवा योग्य"],
  ];
  for (const [prompt, heard] of cases) assert.equal(isEcho(heard, prompt), true, heard);
});

// The microphone delivers 2048 samples at a time, about 43 ms at 48 kHz.
const blocks = (detector, level, count) => {
  for (let i = 0; i < count; i += 1) if (detector.push(level, 2048 / 48)) return true;
  return false;
};

test("a short word interrupts at once, a click does not", () => {
  const detector = new BargeInDetector();
  blocks(detector, 0.05, 40);
  assert.equal(blocks(detector, 0.15, 1), false);
  assert.equal(blocks(detector, 0.05, 10), false);
  assert.equal(blocks(detector, 0.15, 6), true);
});

test("uneven but steady echo does not interrupt", () => {
  const detector = new BargeInDetector();
  for (let i = 0; i < 200; i += 1) assert.equal(blocks(detector, [0.02, 0.06, 0.04, 0.07, 0.01][i % 5], 1), false);
});

test("the echo level is measured again once playback starts", () => {
  const detector = new BargeInDetector();
  blocks(detector, 0.002, 60); // silence while the voice is being prepared
  detector.restart();
  assert.equal(blocks(detector, 0.06, 100), false);
});

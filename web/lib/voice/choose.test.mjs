import assert from "node:assert/strict";
import { test } from "node:test";
import { LANGUAGE_QUESTION, SERVICE_QUESTION, matchLanguage, matchService } from "./choose.ts";

const check = (match, expected, answers) => {
  for (const answer of answers) assert.equal(match(answer), expected, answer);
};

test("each language is recognised in any of the three languages", () => {
  check(matchLanguage, "en", ["English.", "इंग्लिश", "अंग्रेज़ी", "अंग्रेजी में", "इंग्रजी", "इंग्रजीत बोला", "I want English please"]);
  check(matchLanguage, "hi", ["Hindi", "हिंदी।", "हिन्दी", "हिंदी में बात करो"]);
  check(matchLanguage, "mr", ["Marathi", "मराठी", "मराठीत", "मराठी पाहिजे"]);
});

test("no language, or more than one, is unclear", () => {
  check(matchLanguage, null, ["", "yes", "हाँ", "English or Hindi", LANGUAGE_QUESTION.map((q) => q.text).join(" ")]);
});

test("each form is recognised by name", () => {
  check(matchService, "income_certificate", ["Income certificate", "आय प्रमाणपत्र", "इनकम सर्टिफिकेट", "उत्पन्नाचा दाखला"]);
  check(matchService, "domicile_certificate", ["domicile", "मूल निवास प्रमाणपत्र", "अधिवास प्रमाणपत्र", "डोमिसाइल", "रहिवासी दाखला", "residence certificate"]);
  check(matchService, "ration_card", ["Ration card.", "राशन कार्ड", "रेशनकार्ड", "शिधापत्रिका", "the ration card one"]);
});

test("first, second and third follow the spoken order", () => {
  check(matchService, "income_certificate", ["first", "the first one", "पहला", "पहिला", "number one", "१"]);
  check(matchService, "domicile_certificate", ["the second one", "दूसरा वाला", "दुसरा", "2nd"]);
  check(matchService, "ration_card", ["third", "तीसरा", "तिसरे", "क्रमांक तीन"]);
});

test("no form, or more than one, is unclear", () => {
  check(matchService, null, ["", "certificate", "प्रमाणपत्र", "मैं आया हूँ", "one", "first or second", "income or ration", ...Object.values(SERVICE_QUESTION)]);
});

test("someone who cuts in is heard last", () => {
  assert.equal(matchLanguage("हिंदी के लिए English", true), "en");
  assert.equal(matchLanguage("For English say मराठी", true), "mr");
  assert.equal(matchLanguage("हिंदी के लिए English"), null);
  assert.equal(matchService("Income certificate, domicile ration card", true), "ration_card");
});

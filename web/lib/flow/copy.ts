import type { L10n, Language, Service, ServiceField } from "../types";

/** Placeholder until the real office is confirmed. Shown in the visit message. */
export const VISIT_LOCATION = "XYZ location";

const DEPARTMENT: Record<string, L10n> = {
  ration_card: { en: "ration card department", hi: "Ration card विभाग", mr: "Ration card विभाग" },
  income_certificate: {
    en: "income certificate department",
    hi: "Income certificate विभाग",
    mr: "Income certificate विभाग",
  },
  domicile_certificate: {
    en: "domicile certificate department",
    hi: "Domicile certificate विभाग",
    mr: "Domicile certificate विभाग",
  },
};

export const invite = (service: Service, language: Language): string =>
  ({
    en: `Your ${service.name.en} form is ready. Open the link and answer on the call; we will fill it in for you.`,
    hi: `आपका ${service.name.hi} फ़ॉर्म तैयार है। लिंक खोलिए और कॉल पर जवाब दीजिए, हम फ़ॉर्म भर देंगे।`,
    mr: `तुमचा ${service.name.mr} अर्ज तयार आहे. लिंक उघडा आणि कॉलवर उत्तरे द्या, आम्ही अर्ज भरू.`,
  })[language];

export const visit = (service: Service, language: Language): string => {
  const department = (DEPARTMENT[service.id] ?? DEPARTMENT.ration_card)[language];
  return {
    en: `Your application is submitted. For human review and police cross-checking, please visit the ${department} at ${VISIT_LOCATION} with your original documents.`,
    hi: `आपका आवेदन जमा हो गया है। जाँच और पुलिस सत्यापन के लिए कृपया अपने मूल दस्तावेज़ों के साथ ${VISIT_LOCATION} पर ${department} में जाएँ।`,
    mr: `तुमचा अर्ज सादर झाला आहे. तपासणी आणि पोलीस पडताळणीसाठी कृपया मूळ कागदपत्रांसह ${VISIT_LOCATION} येथील ${department}ला भेट द्या.`,
  }[language];
};

export interface FlowCopy {
  openForm: string;
  downloadPdf: string;
  details: string;
  documents: string;
  check: string;
  submit: string;
  submitAction: string;
  submitting: string;
  asking: string;
  youSaid: string;
  fromDocument: string;
  documentSays: string;
  typeIt: string;
  edit: string;
  save: string;
  cancel: string;
  listening: string;
  speaking: string;
  thinking: string;
  resume: string;
  paused: string;
  endCall: string;
  mute: string;
  unmute: string;
  member: string;
  transcript: string;
  typeAnswer: string;
  send: string;
  typeField: string;
  mismatchOne: string;
  mismatchMany: string;
  addFile: string;
  replace: string;
  added: string;
  reading: string;
  useSample: string;
  stillMissing: string;
  readyToSubmit: string;
  submitted: string;
  submittedNote: string;
  reference: string;
}

export const COPY: Record<Language, FlowCopy> = {
  en: {
    openForm: "Open my form",
    downloadPdf: "Download submitted PDF",
    details: "Details",
    documents: "Documents",
    check: "Check",
    submit: "Submit",
    submitAction: "Submit application",
    submitting: "Submitting…",
    asking: "Answer this now",
    youSaid: "You said",
    fromDocument: "From your document",
    documentSays: "Document says",
    typeIt: "Type the right one",
    edit: "Change",
    save: "Save",
    cancel: "Cancel",
    listening: "Listening",
    speaking: "Speaking",
    thinking: "One moment",
    resume: "Continue call",
    paused: "Call paused",
    endCall: "End",
    mute: "Mute",
    unmute: "Unmute",
    member: "Member",
    transcript: "What is being said",
    typeAnswer: "Type your answer",
    send: "Send",
    typeField: "Type",
    mismatchOne: "One detail does not match your document. Please check and update it.",
    mismatchMany: "{count} details do not match your document. Please check and update them.",
    addFile: "Add",
    replace: "Replace",
    added: "Added",
    reading: "Reading…",
    useSample: "Use a sample",
    stillMissing: "Finish the marked items to submit.",
    readyToSubmit: "Everything is filled in. Check it once, then submit.",
    submitted: "Form submitted",
    submittedNote: "We are sending you a message with the next step.",
    reference: "Reference",
  },
  hi: {
    openForm: "मेरा फ़ॉर्म खोलें",
    downloadPdf: "जमा किया गया PDF डाउनलोड करें",
    details: "जानकारी",
    documents: "दस्तावेज़",
    check: "जाँच",
    submit: "जमा",
    submitAction: "आवेदन जमा करें",
    submitting: "जमा हो रहा है…",
    asking: "अभी इसका जवाब दीजिए",
    youSaid: "आपने कहा",
    fromDocument: "आपके दस्तावेज़ से",
    documentSays: "दस्तावेज़ में है",
    typeIt: "सही जानकारी लिखें",
    edit: "बदलें",
    save: "सहेजें",
    cancel: "रद्द करें",
    listening: "सुन रहे हैं",
    speaking: "बोल रहे हैं",
    thinking: "एक क्षण",
    resume: "कॉल जारी रखें",
    paused: "कॉल रुकी है",
    endCall: "समाप्त",
    mute: "म्यूट",
    unmute: "अनम्यूट",
    member: "सदस्य",
    transcript: "बातचीत",
    typeAnswer: "जवाब लिखें",
    send: "भेजें",
    typeField: "लिखें",
    mismatchOne: "एक जानकारी आपके दस्तावेज़ से मेल नहीं खाती। कृपया जाँचकर ठीक करें।",
    mismatchMany: "{count} जानकारियाँ आपके दस्तावेज़ से मेल नहीं खातीं। कृपया जाँचकर ठीक करें।",
    addFile: "जोड़ें",
    replace: "बदलें",
    added: "जोड़ा गया",
    reading: "पढ़ रहे हैं…",
    useSample: "नमूना इस्तेमाल करें",
    stillMissing: "जमा करने के लिए चिह्नित चीज़ें पूरी करें।",
    readyToSubmit: "सब भर गया है। एक बार जाँच लें, फिर जमा करें।",
    submitted: "फ़ॉर्म जमा हो गया",
    submittedNote: "अगले कदम का संदेश भेजा जा रहा है।",
    reference: "संदर्भ",
  },
  mr: {
    openForm: "माझा अर्ज उघडा",
    downloadPdf: "सादर केलेला PDF डाउनलोड करा",
    details: "माहिती",
    documents: "कागदपत्रे",
    check: "तपासणी",
    submit: "सादर",
    submitAction: "अर्ज सादर करा",
    submitting: "सादर होत आहे…",
    asking: "आता याचे उत्तर द्या",
    youSaid: "तुम्ही म्हणालात",
    fromDocument: "तुमच्या कागदपत्रातून",
    documentSays: "कागदपत्रात आहे",
    typeIt: "योग्य माहिती लिहा",
    edit: "बदला",
    save: "जतन करा",
    cancel: "रद्द करा",
    listening: "ऐकत आहोत",
    speaking: "बोलत आहोत",
    thinking: "एक क्षण",
    resume: "कॉल सुरू ठेवा",
    paused: "कॉल थांबला आहे",
    endCall: "समाप्त",
    mute: "म्यूट",
    unmute: "अनम्यूट",
    member: "सदस्य",
    transcript: "संभाषण",
    typeAnswer: "उत्तर लिहा",
    send: "पाठवा",
    typeField: "लिहा",
    mismatchOne: "एक माहिती तुमच्या कागदपत्राशी जुळत नाही. कृपया तपासून दुरुस्त करा.",
    mismatchMany: "{count} माहिती तुमच्या कागदपत्राशी जुळत नाहीत. कृपया तपासून दुरुस्त करा.",
    addFile: "जोडा",
    replace: "बदला",
    added: "जोडले",
    reading: "वाचत आहोत…",
    useSample: "नमुना वापरा",
    stillMissing: "सादर करण्यासाठी खूण केलेल्या गोष्टी पूर्ण करा.",
    readyToSubmit: "सर्व भरले आहे. एकदा तपासा, मग सादर करा.",
    submitted: "अर्ज सादर झाला",
    submittedNote: "पुढच्या पायरीचा संदेश पाठवत आहोत.",
    reference: "संदर्भ",
  },
};

const LOCALE: Record<Language, string> = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };

export function display(value: string, spec: ServiceField, language: Language): string {
  if (spec.type === "date" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return new Date(`${value}T00:00:00`).toLocaleDateString(LOCALE[language], {
      day: "numeric",
      month: "long",
      year: "numeric",
      numberingSystem: "latn",
    });
  }
  if (spec.id === "annual_family_income" && /^\d+$/.test(value)) return `₹ ${Number(value).toLocaleString("en-IN")}`;
  if (spec.type === "phone" && /^\d{10}$/.test(value)) return `${value.slice(0, 5)} ${value.slice(5)}`;
  return value;
}

export const fieldLabel = (spec: ServiceField, language: Language) => spec.label[language].replace(/\s*\(₹\)/, "");

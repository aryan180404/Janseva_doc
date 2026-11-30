"""Fixed citizen-facing sentences in the three languages. No eligibility or office claims.

Replies are short and meant to be spoken aloud.
"""
from __future__ import annotations

_M = {
    # conversation
    "noted": {"en": "Noted.", "hi": "ठीक है, लिख लिया।", "mr": "ठीक आहे, नोंद केली."},
    "not_understood": {
        "en": "Sorry, I didn't quite follow that.",
        "hi": "माफ़ कीजिए, मैं ठीक से समझ नहीं पाया।",
        "mr": "माफ करा, मला नीट समजलं नाही.",
    },
    "not_caught": {
        "en": "Sorry, I didn't hear you there.",
        "hi": "माफ़ कीजिए, आपकी आवाज़ नहीं आई।",
        "mr": "माफ करा, तुमचा आवाज आला नाही.",
    },
    "ask_conflict": {
        "en": "One thing doesn't match. For {label}, you told me {current}, but your document says {proposed}. Which one is right, the first or the second?",
        "hi": "एक बात मेल नहीं खा रही। {label} में आपने {current} बताया था, पर दस्तावेज़ में {proposed} है। सही कौन सा है, पहला या दूसरा?",
        "mr": "एक गोष्ट जुळत नाही. {label} मध्ये तुम्ही {current} सांगितलं, पण कागदपत्रात {proposed} आहे. बरोबर कोणतं, पहिलं की दुसरं?",
    },
    "ask_conflict_again": {
        "en": "Just say first for {current}, second for {proposed}, or tell me the right one.",
        "hi": "बस {current} के लिए पहला, {proposed} के लिए दूसरा कहिए, या सही जानकारी बता दीजिए।",
        "mr": "{current} साठी पहिलं, {proposed} साठी दुसरं म्हणा, किंवा बरोबर माहिती सांगा.",
    },
    "ask_document": {
        "en": "We're nearly done. I just need your {label}. You can add it now, or say later.",
        "hi": "बस हो ही गया। अब आपका यह दस्तावेज़ चाहिए: {label}। अभी जोड़ दीजिए, या कहिए “बाद में”।",
        "mr": "जवळजवळ झालंच. आता तुमचं हे कागदपत्र हवं आहे: {label}. आत्ता जोडा, किंवा “नंतर” म्हणा.",
    },
    "later": {
        "en": "That is fine. Your details are saved. Please upload your {items} on the website or send them on WhatsApp, then call again.",
        "hi": "कोई बात नहीं। आपकी जानकारी सहेज ली गई है। कृपया ये दस्तावेज़ वेबसाइट पर अपलोड करें या WhatsApp पर भेजें, फिर दोबारा कॉल करें: {items}।",
        "mr": "काही हरकत नाही. तुमची माहिती जतन केली आहे. कृपया ही कागदपत्रे वेबसाइटवर अपलोड करा किंवा WhatsApp वर पाठवा, आणि पुन्हा कॉल करा: {items}.",
    },
    "review_intro": {
        "en": "Great, that's everything. Let me read it back to you.",
        "hi": "बहुत बढ़िया, सब हो गया। मैं एक बार पढ़कर सुनाता हूँ।",
        "mr": "छान, सगळं झालं. मी एकदा वाचून दाखवतो.",
    },
    "review_documents": {
        "en": "Documents received: {items}.",
        "hi": "मिले हुए दस्तावेज़: {items}।",
        "mr": "मिळालेली कागदपत्रे: {items}.",
    },
    "review_question": {
        "en": "Does that all sound right? Say yes, or tell me what to change.",
        "hi": "क्या सब सही है? हाँ कहिए, या बताइए क्या बदलना है।",
        "mr": "सगळं बरोबर आहे का? हो म्हणा, किंवा काय बदलायचं ते सांगा.",
    },
    "ask_change": {
        "en": "No problem. What should I change?",
        "hi": "कोई बात नहीं। क्या बदलना है?",
        "mr": "काही हरकत नाही. काय बदलायचं आहे?",
    },
    "names_count": {"en": "{count} names", "hi": "{count} नाम", "mr": "{count} नावे"},
    "sure": {"en": "Sure.", "hi": "ज़रूर।", "mr": "नक्की."},
    "changed": {
        "en": "Sure, I've changed that to {value}.",
        "hi": "ठीक है, मैंने इसे बदलकर {value} कर दिया।",
        "mr": "ठीक आहे, मी ते बदलून {value} केलं.",
    },
    "ask_member": {
        "en": "Besides the head of the family, what is the name of member {number} of {total}?",
        "hi": "मुखिया के अलावा, {total} में से सदस्य {number} का नाम क्या है?",
        "mr": "कुटुंब प्रमुखाव्यतिरिक्त, {total} पैकी सदस्य {number} चे नाव काय आहे?",
    },
    "address_note": {
        "en": "I've got {address}. Just tell me if I got any of that wrong.",
        "hi": "मैंने लिखा है: {address}। कुछ गलत हो तो बता दीजिए।",
        "mr": "मी लिहिलं आहे: {address}. काही चुकलं असेल तर सांगा.",
    },
    "address_check": {
        "en": "I have your address as: {address}. Do you want to add or remove anything? Say no if it is correct.",
        "hi": "आपका पता यह दर्ज किया है: {address}। क्या आप इसमें कुछ जोड़ना या हटाना चाहेंगे? सही हो तो 'नहीं' कहिए।",
        "mr": "तुमचा पत्ता असा नोंदवला आहे: {address}. तुम्हाला यात काही जोडायचे किंवा काढायचे आहे का? बरोबर असल्यास 'नाही' म्हणा.",
    },
    "address_change": {
        "en": "Say what to add or remove, or say the whole address again. Say no to keep it.",
        "hi": "क्या जोड़ना या हटाना है बताइए, या पूरा पता दोबारा बोलिए। ऐसे ही रखना हो तो 'नहीं' कहिए।",
        "mr": "काय जोडायचे किंवा काढायचे ते सांगा, किंवा पूर्ण पत्ता पुन्हा सांगा. तसाच ठेवायचा असल्यास 'नाही' म्हणा.",
    },
    "confirmed": {
        "en": "Your application is confirmed. You can now create the PDF.",
        "hi": "आपके आवेदन की पुष्टि हो गई है। अब आप PDF बना सकते हैं।",
        "mr": "तुमच्या अर्जाची पुष्टी झाली आहे. आता तुम्ही PDF तयार करू शकता.",
    },
    "submit": {
        "en": "This application has NOT been submitted. This prototype cannot submit it. Please submit it yourself, or with an authorised assistant, and keep your original documents ready.",
        "hi": "यह आवेदन जमा नहीं हुआ है। यह प्रोटोटाइप इसे जमा नहीं कर सकता। कृपया इसे स्वयं या किसी अधिकृत सहायक की मदद से जमा करें और अपने मूल दस्तावेज़ तैयार रखें।",
        "mr": "हा अर्ज सादर झालेला नाही. हा प्रोटोटाइप तो सादर करू शकत नाही. कृपया तो स्वतः किंवा अधिकृत सहाय्यकाच्या मदतीने सादर करा आणि तुमची मूळ कागदपत्रे तयार ठेवा.",
    },
    # validation
    "err_empty": {"en": "{label} is empty.", "hi": "{label} खाली है।", "mr": "{label} रिकामे आहे."},
    "err_too_long": {"en": "{label} is too long.", "hi": "{label} बहुत लंबा है।", "mr": "{label} खूप लांब आहे."},
    "err_text": {
        "en": "{label} does not look valid.",
        "hi": "{label} सही नहीं लग रहा है।",
        "mr": "{label} योग्य वाटत नाही.",
    },
    "err_date": {
        "en": "{label} must be a real, past date (YYYY-MM-DD).",
        "hi": "{label} एक सही, बीती हुई तारीख होनी चाहिए (YYYY-MM-DD)।",
        "mr": "{label} ही योग्य, होऊन गेलेली तारीख असावी (YYYY-MM-DD).",
    },
    "err_number": {
        "en": "{label} must be a whole number.",
        "hi": "{label} एक पूर्ण संख्या होनी चाहिए।",
        "mr": "{label} ही पूर्ण संख्या असावी.",
    },
    "err_phone": {
        "en": "{label} must be a 10-digit Indian mobile number.",
        "hi": "{label} 10 अंकों का भारतीय मोबाइल नंबर होना चाहिए।",
        "mr": "{label} हा 10 अंकी भारतीय मोबाईल क्रमांक असावा.",
    },
    "err_pincode": {
        "en": "{label} must be a 6-digit PIN code.",
        "hi": "{label} 6 अंकों का पिन कोड होना चाहिए।",
        "mr": "{label} हा 6 अंकी पिन कोड असावा.",
    },
    "err_years": {
        "en": "{label} must be 120 or less.",
        "hi": "{label} 120 या उससे कम होना चाहिए।",
        "mr": "{label} 120 किंवा त्यापेक्षा कमी असावे.",
    },
    "err_members": {
        "en": "{label} must be between 1 and 50.",
        "hi": "{label} 1 से 50 के बीच होनी चाहिए।",
        "mr": "{label} 1 ते 50 च्या दरम्यान असावी.",
    },
    "warn_differs": {
        "en": "{label} differs from an uploaded document.",
        "hi": "{label} अपलोड किए गए दस्तावेज़ से अलग है।",
        "mr": "{label} अपलोड केलेल्या कागदपत्रापेक्षा वेगळे आहे.",
    },
    "warn_needs_review": {
        "en": "{label} ({filename}) needs a manual check; nothing was read from it.",
        "hi": "{label} ({filename}) की हाथ से जाँच ज़रूरी है; इससे कुछ पढ़ा नहीं गया।",
        "mr": "{label} ({filename}) हाताने तपासणे आवश्यक आहे; त्यातून काहीही वाचले गेले नाही.",
    },
    # document notes
    "note_not_read": {
        "en": "Stored. It was not read automatically; it needs a manual check.",
        "hi": "सहेज लिया गया। इसे अपने-आप पढ़ा नहीं गया; इसकी हाथ से जाँच ज़रूरी है।",
        "mr": "जतन केले. ते आपोआप वाचले गेले नाही; त्याची हाताने तपासणी आवश्यक आहे.",
    },
    "note_nothing_found": {
        "en": "No readable details were found; it needs a manual check.",
        "hi": "कोई पढ़ने योग्य जानकारी नहीं मिली; इसकी हाथ से जाँच ज़रूरी है।",
        "mr": "वाचता येण्याजोगी माहिती सापडली नाही; त्याची हाताने तपासणी आवश्यक आहे.",
    },
    "note_read_failed": {
        "en": "Automatic reading failed; you can try again.",
        "hi": "अपने-आप पढ़ना नहीं हो पाया; आप दोबारा कोशिश कर सकते हैं।",
        "mr": "आपोआप वाचन होऊ शकले नाही; तुम्ही पुन्हा प्रयत्न करू शकता.",
    },
    "note_failed": {
        "en": "The stored file could not be read.",
        "hi": "सहेजी गई फ़ाइल पढ़ी नहीं जा सकी।",
        "mr": "जतन केलेली फाइल वाचता आली नाही.",
    },
    # WhatsApp
    "wa_ask_application": {
        "en": "Please send your application ID. It starts with JS-.",
        "hi": "कृपया अपना आवेदन क्रमांक भेजें। यह JS- से शुरू होता है।",
        "mr": "कृपया तुमचा अर्ज क्रमांक पाठवा. तो JS- ने सुरू होतो.",
    },
    "wa_not_found": {
        "en": "I could not use that application ID with this number. Please check it and send it again.",
        "hi": "इस नंबर से उस आवेदन क्रमांक का उपयोग नहीं हो सका। कृपया जाँचकर दोबारा भेजें।",
        "mr": "या क्रमांकावरून तो अर्ज क्रमांक वापरता आला नाही. कृपया तपासून पुन्हा पाठवा.",
    },
    "wa_linked": {"en": "Application found.", "hi": "आवेदन मिल गया।", "mr": "अर्ज सापडला."},
    "wa_ask_type": {
        "en": "Is this your proof of residence or your photograph? Reply 1 for proof of residence, or 2 for photograph.",
        "hi": "यह आपका निवास प्रमाण है या फ़ोटो? निवास प्रमाण के लिए 1, फ़ोटो के लिए 2 भेजें।",
        "mr": "हा रहिवासाचा पुरावा आहे की छायाचित्र? रहिवासाच्या पुराव्यासाठी 1, छायाचित्रासाठी 2 पाठवा.",
    },
    "wa_received": {"en": "Received: {label}.", "hi": "मिल गया: {label}।", "mr": "मिळाले: {label}."},
    "wa_unsupported": {
        "en": "I can read text messages, photos and PDF files only.",
        "hi": "मैं केवल लिखे हुए संदेश, फ़ोटो और PDF फ़ाइल पढ़ सकता हूँ।",
        "mr": "मी फक्त लिखित संदेश, फोटो आणि PDF फाइल वाचू शकतो.",
    },
    "wa_media_failed": {
        "en": "I could not use that file. Please send a clear photo or PDF under 10 MB.",
        "hi": "यह फ़ाइल उपयोग नहीं हो सकी। कृपया 10 MB से छोटी साफ़ फ़ोटो या PDF भेजें।",
        "mr": "ती फाइल वापरता आली नाही. कृपया 10 MB पेक्षा लहान स्पष्ट फोटो किंवा PDF पाठवा.",
    },
    "wa_pdf_caption": {
        "en": "Application copy - not a certificate, not yet submitted",
        "hi": "आवेदन की प्रति - प्रमाणपत्र नहीं, अभी जमा नहीं",
        "mr": "अर्जाची प्रत - प्रमाणपत्र नाही, अद्याप सादर नाही",
    },
    "wa_pdf_sent": {
        "en": "WhatsApp accepted the PDF for delivery. Delivery is not guaranteed.",
        "hi": "WhatsApp ने PDF भेजने के लिए स्वीकार कर ली है। पहुँचने की गारंटी नहीं है।",
        "mr": "WhatsApp ने PDF पाठवण्यासाठी स्वीकारली आहे. पोहोचण्याची खात्री नाही.",
    },
}

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर",
           "दिसंबर"],
    "mr": ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट", "सप्टेंबर", "ऑक्टोबर",
           "नोव्हेंबर", "डिसेंबर"],
}


def t(key: str, language: str, **values) -> str:
    return _M[key][language].format(**values) if values else _M[key][language]

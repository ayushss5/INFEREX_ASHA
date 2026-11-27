# Hindi review — Bolo ASHA (synthetic demo content)

Please check that each line sounds natural for an ASHA worker (worker lines) or is polite, short and clear (app lines).
Mark corrections inline. Names and the village are fictional.

## A. Worker lines to record (≈2–15 s each)

Record in a quiet room on a phone, natural pace, as an ASHA worker would speak. Save as MP3 (or M4A) with the filename shown.

| # | File | Line | What it demonstrates |
|---|---|---|---|
| 1 | `visit_main.mp3` | आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा। दो बच्चों का measles का टीका बाकी है, नहीं, सिर्फ एक का। | normal visit + code-mixed terms (PHC, measles) + self-correction 2→1 |
| 2 | `answer_age.mp3` | सात साल। | answer to the clarification question about age |
| 3 | `answer_dont_know.mp3` | पता नहीं। | 'don't know' answer |
| 4 | `correct_households.mp3` | नहीं, घर तेरह थे। | correction after the read-back (12 → 13 houses) |
| 5 | `yes_but.mp3` | हाँ, लेकिन उम्र आठ साल है। | 'yes, but…' — must be treated as a correction |
| 6 | `confirm_yes.mp3` | हाँ, सही है। | final confirmation |
| 7 | `unclear.mp3` | हम्म… | unclear reply — app should ask again |

## B. What the app says (text always shown; audio optional)

`{…}` are filled in by the app. Example after the demo visit:

- Question: **रमेश जी के बेटे की उम्र कितनी है?**
- Read-back: **आपने रामपुर में 12 घर देखे। 1 बच्चे का measles का टीका बाकी है। रमेश जी के बेटे को 3 दिन से बुखार है, PHC भेजा। उम्र 7 साल। क्या सब सही है?**

| Key | Text |
|---|---|
| `welcome` | नमस्ते! बोलो आशा में आपका स्वागत है। |
| `press_to_speak` | आज की विज़िट बताने के लिए बटन दबाइए। |
| `ask.village` | आप आज किस गाँव में गईं? |
| `ask.households_visited` | आज आपने कितने घर देखे? |
| `ask.vaccine` | कौन सा टीका बाकी है? |
| `ask.count` | कितने बच्चों का टीका? |
| `ask.person_name` | बीमार व्यक्ति का नाम क्या है? |
| `ask.symptoms` | {who} को क्या तकलीफ़ है? |
| `ask.referred_to` | {who} को कहाँ भेजा? |
| `ask.age_years` | {who} की उम्र कितनी है? |
| `ask.duration_days` | {who} को कितने दिन से तकलीफ़ है? |
| `who.relation` | {person_name} {relation} |
| `who.self` | {person_name} |
| `who.unknown` | मरीज़ |
| `rel.son` | के बेटे |
| `rel.daughter` | की बेटी |
| `rel.wife` | की पत्नी |
| `rel.husband` | के पति |
| `rel.mother` | की माँ |
| `rel.father` | के पिता |
| `rel.grandson` | के पोते |
| `rel.granddaughter` | की पोती |
| `rel.daughter_in_law` | की बहू |
| `children.one` | {n} बच्चे |
| `children.other` | {n} बच्चों |
| `duration` | {n} दिन से  |
| `age_sentence` | उम्र {n} साल। |
| `age_unknown_sentence` | उम्र पता नहीं। |
| `unknown` | ? |
| `readback.households` | आपने {village} में {n} घर देखे। |
| `readback.vaccine_due` | {children} का {vaccine} का टीका बाकी है। |
| `readback.vaccine_given` | {children} को {vaccine} का टीका लगा। |
| `readback.sick_referral` | {who} को {duration}{symptoms} है, {referred_to} भेजा। |
| `readback.home_visit` | {who} के घर गईं। |
| `readback.question` | क्या सब सही है? |
| `repeat_prefix` | माफ़ कीजिए, समझ नहीं आया। |
| `repeat_yes_no` | माफ़ कीजिए, समझ नहीं आया। कृपया हाँ या नहीं बोलिए। |
| `ask_correction` | क्या बदलना है? बताइए। |
| `ask_which` | किसके बारे में? थोड़ा और बताइए। |
| `too_short` | आवाज़ साफ़ नहीं आई। कृपया फिर से बोलिए। |
| `saved` | विज़िट सेव हो गई। धन्यवाद! |
| `picker_hint` | नीचे से चुनिए। |
| `network_retry` | इंटरनेट नहीं मिल रहा। दोबारा कोशिश कीजिए। |

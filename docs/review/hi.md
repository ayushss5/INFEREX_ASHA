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

New in this round (each line is what the app produced in its tests):

- Who is sick, when she names a household but not who is ill (*"रमेश जी के घर में तीन दिन से बुखार है"*): **क्या बीमार रमेश जी खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो रमेश जी से उनका क्या रिश्ता है?** (Since 29 Nov, *"सीता को तीन दिन से बुखार है"* is taken to mean Sita is ill, and nothing is asked: see section E.)
- If she does not know who is sick, the app asks nothing more about the patient, and the read-back names the household instead: **रमेश जी के परिवार के मरीज़ को 3 दिन से बुखार है, PHC भेजा।**
- After an unsure answer (*"शायद सात साल"*): **ठीक-ठीक बताइए — रमेश जी के बेटे की उम्र कितनी है? पक्का न पता हो तो 'पता नहीं' कहिए।**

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
| `ask.referred_to` | {who} को कहाँ रेफ़र किया? |
| `ask.age_years` | {who} की उम्र कितनी है? |
| `ask.duration_days` | {who} को बीमार हुए कितने दिन हो गए? |
| `ask.relation` | क्या बीमार {person_name} खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो {person_name} से उनका क्या रिश्ता है? |
| `who.relation` | {person_name} {relation} |
| `who.self` | {person_name} |
| `who.unknown` | मरीज़ |
| `who.household` | {person_name} के परिवार के मरीज़ |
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
| `repeat_unsure` | ठीक-ठीक बताइए — {question} पक्का न पता हो तो 'पता नहीं' कहिए। |
| `ask_correction` | क्या बदलना है? बताइए। |
| `ask_which` | किसके बारे में? थोड़ा और बताइए। |
| `too_short` | आवाज़ साफ़ नहीं आई। कृपया फिर से बोलिए। |
| `saved` | विज़िट सेव हो गई। धन्यवाद! |
| `picker_hint` | नीचे से चुनिए। |
| `network_retry` | इंटरनेट नहीं मिल रहा। दोबारा कोशिश कीजिए। |

## C. New screen text, and words the app listens for

The app reads these from `languages/hi/ui.json` and `languages/hi/lexicon.json`.

| Key | Text | Where it appears |
|---|---|---|
| `stt_unavailable` | बोलकर पहचान अभी काम नहीं कर रही है। कृपया नीचे लिखकर बताइए। | the speech service is down; typing still works |
| `recording_unusable` | रिकॉर्डिंग इस्तेमाल नहीं हो सकी। कृपया फिर से रिकॉर्ड कीजिए। | a silent or unusable recording |
| `spoken_tag` | बोला गया | label on a transcript line she spoke (beside "scripted" and "typed") |
| `rel.self` | खुद | the relation row of her register when the named person is the patient |

- **Choices for "who is sick"** (large buttons after two unclear answers): खुद · बेटा · बेटी · पत्नी · पति · माँ · पिता · पोता · पोती · बहू
- **Words taken to mean "that person themself":** खुद · ख़ुद · स्वयं
- **Words that make an answer unsure** (the value is not taken as fact, and the app asks again):
  - anywhere in the answer: शायद · अंदाज़न · अंदाजन · मुझे लगता है · लगता है · पक्का नहीं · ठीक से याद नहीं · ठीक से पता नहीं
  - only right before a number: लगभग · करीब · क़रीब · तकरीबन (because "करीब" also means "near": "PHC के करीब" is not unsure)

Questions for the reviewer:
1. "बीमार कौन है — सीता खुद, या उनके परिवार में कोई और?" — natural? Would an ASHA worker rather hear "वही" than "खुद"?
2. "रमेश जी के परिवार के मरीज़" — acceptable when she does not know who in the family is ill?
3. "ठीक-ठीक बताइए — … पक्का न पता हो तो 'पता नहीं' कहिए।" — polite and clear enough?
4. Which other words do workers use when unsure of an age or a count? Is "सात साल होगी" (presumptive) usually unsure? The app does not treat "होगा/होगी" alone as unsure, because "PHC भेजना होगा" is not.

## D. Programme visits (new, 28 Nov 2026)

Pregnancy, newborn and young-child visits ask only for facts in official guidelines (`backend/app/knowledge/programs.json` lists each source). Please check that each line is natural and correct.

| Key | Text |
|---|---|
| `ask.person_name.pregnancy` | गर्भवती महिला का नाम क्या है? |
| `ask.person_name.newborn` | बच्चे की माँ का नाम क्या है? |
| `ask.person_name.child` | बच्चे का नाम क्या है? |
| `ask.pregnancy_month` | {who} को कितने महीने का गर्भ है? |
| `ask.anc_checkups` | {who} की अब तक कितनी प्रसव-पूर्व जाँचें (ANC) हुई हैं? |
| `ask.baby_age_days` | {who} का बच्चा कितने दिन का है? |
| `ask.delivery_place` | बच्चे का जन्म घर पर हुआ या अस्पताल में? |
| `ask.breastfeeding` | क्या बच्चा माँ का दूध पी रहा है? |
| `ask.child_age_months` | {who} की उम्र कितने महीने है? |
| `ask.immunization_up_to_date` | क्या {who} को उम्र के हिसाब से सारे टीके लग चुके हैं (MCP कार्ड के अनुसार)? |
| `readback.pregnancy_month` | {who} को {n} महीने का गर्भ है। |
| `readback.anc_checkups` | अब तक {n} प्रसव-पूर्व जाँचें (ANC) हुई हैं। |
| `readback.baby_age_days` | {who} का बच्चा {n} दिन का है। |
| `readback.delivery_place.home` | जन्म घर पर हुआ। |
| `readback.delivery_place.facility` | जन्म अस्पताल में हुआ। |
| `readback.breastfeeding.yes` | बच्चा माँ का दूध पी रहा है। |
| `readback.breastfeeding.no` | बच्चा माँ का दूध नहीं पी रहा है। |
| `readback.child_age_months` | {who} की उम्र {n} महीने है। |
| `readback.immunization_up_to_date.yes` | उम्र के हिसाब से सारे टीके लग चुके हैं। |
| `readback.immunization_up_to_date.no` | उम्र के हिसाब से सारे टीके नहीं लगे हैं। |
| `entry.pregnancy` | गर्भवती महिला |
| `entry.newborn` | नवजात शिशु |
| `entry.child` | छोटा बच्चा |
| `field.pregnancy_month` | गर्भ का महीना |
| `field.anc_checkups` | प्रसव-पूर्व जाँचें |
| `field.baby_age_days` | बच्चे की उम्र (दिन) |
| `field.delivery_place` | जन्म कहाँ हुआ |
| `field.breastfeeding` | माँ का दूध |
| `field.child_age_months` | उम्र (महीने) |
| `field.immunization_up_to_date` | टीके पूरे |
| `choice.delivery_place.home` | घर पर |
| `choice.delivery_place.facility` | अस्पताल में |

Questions for the reviewer:
1. "{who} को कितने महीने का गर्भ है?" — natural for an ASHA worker, or would she say "कितने महीने की गर्भवती हैं"?
2. "प्रसव-पूर्व जाँचें (ANC)" — do workers say ANC, "जाँच", or "चेकअप"?
3. "क्या {who} को उम्र के हिसाब से सारे टीके लग चुके हैं (MCP कार्ड के अनुसार)?" — clear and correct?
4. Words the app accepts for "born in a facility": अस्पताल, हॉस्पिटल, PHC, CHC, स्वास्थ्य केंद्र, सरकारी अस्पताल. Anything missing (e.g. "डिलीवरी सेंटर")?

## E. Who is ill, how long, and the referral (new, 29 Nov 2026)

What changed: a name given in reply to "बीमार व्यक्ति का नाम क्या है?" is taken as the patient; the app now always asks
how long the person has been ill; and it asks first whether she referred the person, and only after a "हाँ", where.
Each line below is what the app produced in its tests (fictional names).

- *"राहुल।"* in reply to the name question → no question about who is ill; next: **राहुल को बीमार हुए कितने दिन हो गए?**
- *"मेरी माँ सीता।"* → the patient is Sita, her mother; read-back: **आपने बताया कि आपकी माँ सीता को 2 दिन से बुखार है और उन्हें जिला अस्पताल भेजा।**
- Referral, first: **क्या आपने राहुल को किसी स्वास्थ्य केंद्र या अस्पताल में रेफ़र किया?** After *"हाँ"*: **राहुल को कहाँ रेफ़र किया?** After *"नहीं, रेफ़र नहीं किया।"* nothing more is asked, and the read-back says **आपने बताया कि राहुल को रेफ़र नहीं किया।**
- A name correction, *"माफ़ कीजिए, नाम रोहित है।"*, renames the same patient and keeps everything else.

| Key | Text |
|---|---|
| `ask.relation` | क्या बीमार {person_name} खुद हैं, या उनके परिवार का कोई और? कोई और हो, तो {person_name} से उनका क्या रिश्ता है? |
| `ask.duration_days` | {who} को बीमार हुए कितने दिन हो गए? |
| `ask.referred` | क्या आपने {who} को किसी स्वास्थ्य केंद्र या अस्पताल में रेफ़र किया? |
| `ask.referred_to` | {who} को कहाँ रेफ़र किया? |
| `who.patient` | {person_name} {relation} {patient_name} (e.g. "रमेश जी के बेटे राहुल") |
| `who.patient_speaker` | आप{relation} {patient_name} (e.g. "आपकी माँ सीता") |
| `who.patient_relation` | {relation_nom} {patient_name} (e.g. "बेटी प्रिया", when whose daughter is not said) |
| `rel.brother` / `rel.sister` | के भाई / की बहन |
| `readback.no_referral` | आपने बताया कि {who} को रेफ़र नहीं किया। |
| `readback.referred_place_unknown` | आपने {who} को रेफ़र किया, पर कहाँ, यह पता नहीं। |
| `field.patient_name` (screen) | मरीज़ का अपना नाम |
| `field.referred` (screen) | रेफ़र किया |

Words the app listens for (`languages/hi/lexicon.json`): how long — "दिन", "हफ्ते/हफ़्ते", "कल से" (= 1 day), "परसों से" (= 2 days);
not referred — "रेफ़र नहीं किया", "नहीं भेजा", "अभी नहीं"; referred — "रेफ़र किया", "भेज दिया"; brother and sister only after
"मेरा/मेरी/उसका/उनका…" ("मेरा भाई"), because "भाई" alone is also a form of address ("रमेश भाई").

Questions for the reviewer:
1. "राहुल को बीमार हुए कितने दिन हो गए?" — natural? (Suggested alternative: "राहुल कितने दिनों से बीमार है?", which does not fit every name form, e.g. "रमेश जी के बेटे".)
2. Is "कल से" (since yesterday) always 1 day in this context, or could workers mean "from tomorrow"?
3. "आपकी माँ सीता" — natural for "my mother Sita" said by a worker? Or would she be quoting the household?

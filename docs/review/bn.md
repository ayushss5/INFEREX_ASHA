# Bengali review — Bolo ASHA (synthetic demo content)

Draft text written by a non-native speaker. Please correct anything that sounds unnatural for an ASHA worker in West Bengal.
Names and the village are fictional. **Needed by 29 Nov.** Mark corrections inline; the app reads these from `languages/bn/*.json`.

## A. Worker lines (record after Hindi works)

| # | File | Line | What it demonstrates |
|---|---|---|---|
| 1 | `visit_main.mp3` | আজ সোনারপুরে বারোটা বাড়ি গেলাম। রহিম ভাইয়ের মেয়ের তিন দিন ধরে জ্বর, পি এইচ সি-তে পাঠিয়েছি। দুটো বাচ্চার measles-এর টিকা বাকি, না, শুধু একটার। | normal visit + code-mixed terms (PHC, measles) + self-correction 2→1 |
| 2 | `answer_age.mp3` | সাত বছর। | answer to the age question |
| 3 | `answer_dont_know.mp3` | জানি না। | 'don't know' |
| 4 | `correct_households.mp3` | না, বাড়ি তেরোটা ছিল। | correction 12 → 13 houses |
| 5 | `yes_but.mp3` | হ্যাঁ, কিন্তু বয়স আট বছর। | 'yes, but…' = correction |
| 6 | `confirm_yes.mp3` | হ্যাঁ, ঠিক আছে। | confirmation |
| 7 | `unclear.mp3` | হুম… | unclear reply — app asks again |

## B. What the app says

Generated examples from the demo visit:

- Question: **রহিম ভাই-এর মেয়ের বয়স কত?**
- Read-back: **আপনি সোনারপুর-এ 12টা বাড়ি গিয়েছেন। রহিম ভাই-এর মেয়ের 3 দিন ধরে জ্বর, PHC-তে পাঠানো হয়েছে। বয়স 7 বছর। 1টা বাচ্চার measles-এর টিকা বাকি। সব ঠিক আছে?**

New in this round (each line is what the app produced in its tests):

- Who is sick, when it is not clear. The speech recogniser heard "রহিম ভাইয়ের মেয়ের" as "রহিম ভাইজের মেজের", and the app asked instead of guessing: **অসুস্থ কি রহিম ভাইজ নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, রহিম ভাইজ-এর সঙ্গে তাঁর সম্পর্ক কী?**
- If she does not know who is sick, the app asks nothing more about the patient, and the read-back names the household instead: **রহিম ভাই-এর পরিবারের রোগীর 3 দিন ধরে জ্বর, PHC-তে পাঠানো হয়েছে।**
- After an unsure answer (*"মনে হয় সাত বছর"*): **ঠিক করে বলুন — রহিম ভাই-এর মেয়ের বয়স কত? নিশ্চিত না হলে 'জানি না' বলুন।**

| Key | Text |
|---|---|
| `welcome` | নমস্কার! বলো আশা-য় আপনাকে স্বাগত। |
| `press_to_speak` | আজকের ভিজিটের কথা বলতে বোতাম টিপুন। |
| `ask.village` | আজ আপনি কোন গ্রামে গিয়েছিলেন? |
| `ask.households_visited` | আজ আপনি কটা বাড়ি গিয়েছিলেন? |
| `ask.vaccine` | কোন টিকা বাকি আছে? |
| `ask.count` | কটা বাচ্চার টিকা? |
| `ask.person_name` | অসুস্থ মানুষটির নাম কী? |
| `ask.symptoms` | {who} কী সমস্যা? |
| `ask.referred_to` | {who} ক্ষেত্রে, কোথায় রেফার করেছেন? |
| `ask.age_years` | {who} বয়স কত? |
| `ask.duration_days` | {who} কত দিন ধরে অসুখ? |
| `ask.relation` | অসুস্থ কি {person_name} নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, {person_name}-এর সঙ্গে তাঁর সম্পর্ক কী? |
| `who.relation` | {person_name}-এর {relation} |
| `who.self` | {person_name}-এর |
| `who.unknown` | রোগীর |
| `who.household` | {person_name}-এর পরিবারের রোগীর |
| `rel.son` | ছেলের |
| `rel.daughter` | মেয়ের |
| `rel.wife` | স্ত্রীর |
| `rel.husband` | স্বামীর |
| `rel.mother` | মায়ের |
| `rel.father` | বাবার |
| `rel.grandson` | নাতির |
| `rel.granddaughter` | নাতনির |
| `rel.daughter_in_law` | বউমার |
| `children.one` | {n}টা বাচ্চার |
| `children.other` | {n}টা বাচ্চার |
| `duration` | {n} দিন ধরে  |
| `age_sentence` | বয়স {n} বছর। |
| `age_unknown_sentence` | বয়স জানা নেই। |
| `unknown` | ? |
| `readback.households` | আপনি {village}-এ {n}টা বাড়ি গিয়েছেন। |
| `readback.vaccine_due` | {children} {vaccine}-এর টিকা বাকি। |
| `readback.vaccine_given` | {children} {vaccine}-এর টিকা দেওয়া হয়েছে। |
| `readback.sick_referral` | {who} {duration}{symptoms}, {referred_to}-তে পাঠানো হয়েছে। |
| `readback.home_visit` | {who} বাড়ি গিয়েছেন। |
| `readback.question` | সব ঠিক আছে? |
| `repeat_prefix` | মাফ করবেন, বুঝতে পারিনি। |
| `repeat_yes_no` | মাফ করবেন, বুঝতে পারিনি। দয়া করে হ্যাঁ বা না বলুন। |
| `repeat_unsure` | ঠিক করে বলুন — {question} নিশ্চিত না হলে 'জানি না' বলুন। |
| `ask_correction` | কী বদলাতে হবে? বলুন। |
| `ask_which` | কার কথা বলছেন? একটু বলুন। |
| `too_short` | আওয়াজ পরিষ্কার আসেনি। আবার বলুন। |
| `saved` | ভিজিট সেভ হয়েছে। ধন্যবাদ! |
| `picker_hint` | নিচ থেকে বেছে নিন। |
| `network_retry` | ইন্টারনেট পাওয়া যাচ্ছে না। আবার চেষ্টা করুন। |

## C. New screen text, and words the app listens for

The app reads these from `languages/bn/ui.json` and `languages/bn/lexicon.json`.

| Key | Text | Where it appears |
|---|---|---|
| `stt_unavailable` | কথা শুনে লেখার ব্যবস্থা এখন কাজ করছে না। দয়া করে নিচে লিখে জানান। | the speech service is down; typing still works |
| `recording_unusable` | রেকর্ডিংটি ব্যবহার করা যায়নি। দয়া করে আবার রেকর্ড করুন। | a silent or unusable recording |
| `spoken_tag` | বলা হয়েছে | label on a transcript line she spoke (beside "scripted" and "typed") |
| `rel.self` | নিজে | the relation row of her register when the named person is the patient |

- **Choices for "who is sick"** (large buttons after two unclear answers): নিজে · ছেলে · মেয়ে · বউ · স্বামী · মা · বাবা · নাতি · নাতনি · বউমা
- **Words taken to mean "that person themself":** নিজে · নিজেই
- **Words that make an answer unsure** (the value is not taken as fact, and the app asks again):
  - anywhere in the answer: মনে হয় · সম্ভবত · হয়তো · বোধহয় · আনুমানিক · ঠিক মনে নেই · ঠিক জানি না
  - only right before a number: প্রায়
- **Facility words written as one word** (the speech recogniser wrote "পিএইচসিতে"): পিএইচসিতে → PHC · সিএইচসিতে → CHC

Questions for the reviewer:
1. Is "ভিজিট" natural, or "পরিদর্শন" / "বাড়ি যাওয়া"?
2. Do ASHA workers say "PHC" in English, or "প্রাথমিক স্বাস্থ্য কেন্দ্র"?
3. The app builds "রহিম ভাই-এর" automatically from a name. Acceptable, or should it always try "ভাইয়ের"?
4. "{who} ক্ষেত্রে কোথায় পাঠিয়েছেন?" — natural?
5. "অসুস্থ কে — রহিম ভাই নিজে, নাকি ওঁর পরিবারের অন্য কেউ?" — natural? "ওঁর" or "ওনার"?
6. "রহিম ভাই-এর পরিবারের রোগীর" — acceptable when she does not know who in the family is ill?
7. "ঠিক করে বলুন — … নিশ্চিত না হলে 'জানি না' বলুন।" — polite and clear enough?
8. Which other words do workers use when unsure of an age or a count? Is "সাত বছর হবে" on its own usually unsure? The app does not treat "হবে" alone as unsure, because "পাঠাতে হবে" is not.

## D. Programme visits (new, 28 Nov 2026)

Pregnancy, newborn and young-child visits ask only for facts in official guidelines (`backend/app/knowledge/programs.json` lists each source). Please check that each line is natural and correct.

| Key | Text |
|---|---|
| `ask.person_name.pregnancy` | গর্ভবতী মহিলার নাম কী? |
| `ask.person_name.newborn` | বাচ্চার মায়ের নাম কী? |
| `ask.person_name.child` | বাচ্চার নাম কী? |
| `ask.pregnancy_month` | {who} গর্ভাবস্থা কত মাসের? |
| `ask.anc_checkups` | {who} এখন পর্যন্ত কটা প্রসবপূর্ব পরীক্ষা (ANC) হয়েছে? |
| `ask.baby_age_days` | {who} বাচ্চার বয়স কত দিন? |
| `ask.delivery_place` | বাচ্চার জন্ম বাড়িতে হয়েছে, না হাসপাতালে? |
| `ask.breastfeeding` | বাচ্চা কি মায়ের দুধ খাচ্ছে? |
| `ask.child_age_months` | {who} বয়স কত মাস? |
| `ask.immunization_up_to_date` | {who} বয়স অনুযায়ী সব টিকা কি হয়ে গেছে (MCP কার্ড দেখে)? |
| `readback.pregnancy_month` | {who} গর্ভাবস্থা {n} মাসের। |
| `readback.anc_checkups` | এখন পর্যন্ত {n}টা প্রসবপূর্ব পরীক্ষা (ANC) হয়েছে। |
| `readback.baby_age_days` | {who} বাচ্চার বয়স {n} দিন। |
| `readback.delivery_place.home` | জন্ম বাড়িতে হয়েছে। |
| `readback.delivery_place.facility` | জন্ম হাসপাতালে হয়েছে। |
| `readback.breastfeeding.yes` | বাচ্চা মায়ের দুধ খাচ্ছে। |
| `readback.breastfeeding.no` | বাচ্চা মায়ের দুধ খাচ্ছে না। |
| `readback.child_age_months` | {who} বয়স {n} মাস। |
| `readback.immunization_up_to_date.yes` | বয়স অনুযায়ী সব টিকা হয়ে গেছে। |
| `readback.immunization_up_to_date.no` | বয়স অনুযায়ী সব টিকা হয়নি। |
| `entry.pregnancy` | গর্ভবতী মহিলা |
| `entry.newborn` | নবজাতক |
| `entry.child` | ছোট শিশু |
| `field.pregnancy_month` | গর্ভাবস্থার মাস |
| `field.anc_checkups` | প্রসবপূর্ব পরীক্ষা |
| `field.baby_age_days` | বাচ্চার বয়স (দিন) |
| `field.delivery_place` | জন্ম কোথায় |
| `field.breastfeeding` | মায়ের দুধ |
| `field.child_age_months` | বয়স (মাস) |
| `field.immunization_up_to_date` | টিকা সম্পূর্ণ |
| `choice.delivery_place.home` | বাড়িতে |
| `choice.delivery_place.facility` | হাসপাতালে |

Questions for the reviewer:
1. "{who} গর্ভাবস্থা কত মাসের?" — the app's {who} is always a genitive ("সীতা-এর", "রহিম ভাই-এর স্ত্রীর"). Natural?
2. "প্রসবপূর্ব পরীক্ষা (ANC)" — do workers say ANC or "চেকআপ"?
3. "{who} বয়স অনুযায়ী সব টিকা কি হয়ে গেছে (MCP কার্ড দেখে)?" — clear and correct?
4. Words the app accepts for "born in a facility": হাসপাতাল, হাসপাতালে, PHC, CHC, স্বাস্থ্যকেন্দ্র. Anything missing?

## E. Who is ill, how long, and the referral (new, 29 Nov 2026)

What changed: a name given in reply to "অসুস্থ মানুষটির নাম কী?" is taken as the patient; the app now always asks how long
the person has been ill; and it asks first whether she referred the person, and only after a "হ্যাঁ", where.
Each line below is what the app produced in its tests (fictional names).

- *"রাহুল।"* in reply to the name question → no question about who is ill; next: **রাহুল-এর কত দিন ধরে অসুখ?**
- *"রাহুলের তিন দিন ধরে জ্বর"* in the report → Rahul is the patient, nothing is asked about who is ill. *"রহিম ভাইয়ের মেজের … জ্বর"* (a misheard relation word between the name and the illness) is still asked about.
- *"আমার মা সীতা।"* → the patient is Sita, her mother; read-back: **আপনি জানিয়েছেন যে আপনার মা সীতা-এর 3 দিন ধরে fever এবং CHC-তে পাঠানো হয়েছে।**
- Referral, first: **রাহুল-এর ক্ষেত্রে, আপনি কি কোনো স্বাস্থ্যকেন্দ্র বা হাসপাতালে রেফার করেছেন?** After *"হ্যাঁ"*: **রাহুল-এর ক্ষেত্রে, কোথায় রেফার করেছেন?** After *"না, রেফার করিনি।"* nothing more is asked, and the read-back says **আপনি জানিয়েছেন যে রাহুল-এর ক্ষেত্রে রেফার করা হয়নি।**
- A name correction, *"দুঃখিত, নাম রোহিত।"*, renames the same patient and keeps everything else.

| Key | Text |
|---|---|
| `ask.relation` | অসুস্থ কি {person_name} নিজে, নাকি ওঁর পরিবারের অন্য কেউ? অন্য কেউ হলে, {person_name}-এর সঙ্গে তাঁর সম্পর্ক কী? |
| `ask.duration_days` | {who} কত দিন ধরে অসুখ? |
| `ask.referred` | {who} ক্ষেত্রে, আপনি কি কোনো স্বাস্থ্যকেন্দ্র বা হাসপাতালে রেফার করেছেন? |
| `ask.referred_to` | {who} ক্ষেত্রে, কোথায় রেফার করেছেন? |
| `who.patient` | {person_name}-এর {relation_nom} {patient_name}-এর (e.g. "রমেশ জি-এর ছেলে রাহুল-এর") |
| `who.patient_speaker` | আপনার {relation_nom} {patient_name}-এর (e.g. "আপনার মা সীতা-এর") |
| `who.patient_relation` | {relation_nom} {patient_name}-এর (e.g. "মেয়ে প্রিয়া-এর", when whose daughter is not said) |
| `rel.brother` / `rel.sister` | ভাইয়ের / বোনের |
| `readback.no_referral` | আপনি জানিয়েছেন যে {who} ক্ষেত্রে রেফার করা হয়নি। |
| `readback.referred_place_unknown` | {who} ক্ষেত্রে রেফার করেছেন, কিন্তু কোথায় তা জানা নেই। |
| `field.patient_name` (screen) | রোগীর নিজের নাম |
| `field.referred` (screen) | রেফার করা হয়েছে |

Words the app listens for (`languages/bn/lexicon.json`): how long — "দিন", "সপ্তাহ", "গতকাল থেকে" / "কাল থেকে" (= 1 day),
"পরশু থেকে" (= 2 days); not referred — "রেফার করিনি", "রেফার করা হয়নি", "পাঠাইনি"; referred — "রেফার করেছি", "পাঠিয়েছি";
brother and sister only after "আমার/ওর/ওঁর/তার…" ("আমার ভাই"), because "ভাই" alone is also a form of address ("রহিম ভাই").

Questions for the reviewer:
1. "রাহুল-এর কত দিন ধরে অসুখ?" — natural? (Suggested alternative: "ব্যক্তিটি কত দিন ধরে অসুস্থ?")
2. "{who} ক্ষেত্রে, আপনি কি …" — natural, or would "রাহুলকে কি কোনো স্বাস্থ্যকেন্দ্রে রেফার করেছেন?" be better? (The app builds "{who}" as a genitive, "রাহুল-এর".)
3. "আপনার মা সীতা-এর" — acceptable, or should it be "সীতার"?

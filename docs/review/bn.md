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
| `ask.referred_to` | {who} ক্ষেত্রে কোথায় পাঠিয়েছেন? |
| `ask.age_years` | {who} বয়স কত? |
| `ask.duration_days` | {who} কত দিন ধরে সমস্যা? |
| `who.relation` | {person_name}-এর {relation} |
| `who.self` | {person_name}-এর |
| `who.unknown` | রোগীর |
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
| `ask_correction` | কী বদলাতে হবে? বলুন। |
| `ask_which` | কার কথা বলছেন? একটু বলুন। |
| `too_short` | আওয়াজ পরিষ্কার আসেনি। আবার বলুন। |
| `saved` | ভিজিট সেভ হয়েছে। ধন্যবাদ! |
| `picker_hint` | নিচ থেকে বেছে নিন। |
| `network_retry` | ইন্টারনেট পাওয়া যাচ্ছে না। আবার চেষ্টা করুন। |

Questions for the reviewer:
1. Is "ভিজিট" natural, or "পরিদর্শন" / "বাড়ি যাওয়া"?
2. Do ASHA workers say "PHC" in English, or "প্রাথমিক স্বাস্থ্য কেন্দ্র"?
3. The app builds "রহিম ভাই-এর" automatically from a name. Acceptable, or should it always try "ভাইয়ের"?
4. "{who} ক্ষেত্রে কোথায় পাঠিয়েছেন?" — natural?

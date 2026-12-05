# Phase 4 — Entity extraction

Extractor: **gazetteer**. Section 5.2's grounding rule is applied to every
candidate: a surface form that cannot be located in the review is dropped.

- Reviews processed: **15466**
- Grounded mentions: **7716**
- Reviews with at least one: 3705
- Distinct surface forms: 748

## Grounding

- Candidates proposed: 7716
- Kept: 7716
- Dropped: 0 (**0.0%**)

| match kind | mentions |
| --- | --- |
| exact | 7716 |

## By entity type

| type | mentions |
| --- | --- |
| ACCESS | 573 |
| ACTIVITY | 2059 |
| FOOD | 1008 |
| PLACE | 3784 |
| TIP | 292 |

## Most-mentioned surfaces

| surface | mentions |
| --- | --- |
| Bandarban | 387 |
| picnic | 352 |
| কক্সবাজার | 328 |
| Cox's Bazar | 241 |
| বান্দরবান | 230 |
| boat ride | 223 |
| Padma | 189 |
| পিকনিক | 147 |
| সিএনজি | 145 |
| পদ্মা | 134 |
| CNG | 133 |
| সীতাকুণ্ড | 128 |
| বাগেরহাট | 122 |
| trekking | 120 |
| পেয়ারা | 120 |
| swimming | 117 |
| hiking | 101 |
| Bagerhat | 97 |
| guava | 96 |
| Sonargaon | 93 |

## Mentions written in Bangla script

- **2843** mention(s) in 1192 review(s), from the reviewed spellings in `place_names_bn.csv` and `food_activity_lexicon.csv`

## Foods, activities and transport

Every spelling below was found in real review text before it was added
(`food_activity_lexicon.csv`, which also records each rejected spelling and why).

| type | concept | reviews | mentions | spellings found |
| --- | --- | --- | --- | --- |
| FOOD | Seafood | 102 | 107 | sea food, seafood, seafood shack, সামুদ্রিক মাছ |
| FOOD | Guava | 94 | 249 | guava, পেয়ারা, পেয়ারা মাখা |
| FOOD | Street food | 67 | 71 | street food |
| FOOD | Fuchka | 42 | 45 | fuchka, phuchka, ফুচকা |
| FOOD | Green coconut (dab) | 32 | 44 | coconut water, fresh coconut, green coconut, ডাব |
| FOOD | Barbecue | 31 | 33 | barbecue, bbq, বারবিকিউ |
| FOOD | Tea stalls | 31 | 32 | tea stall, টং |
| FOOD | Mango | 30 | 33 | mango, আমের |
| FOOD | Chotpoti | 28 | 30 | chotpoti, চটপটি |
| FOOD | Fried fish | 22 | 23 | fish fry, fried fish, ভাজা মাছ, মাছ ভাজা |
| FOOD | Ice cream | 21 | 22 | ice cream, আইসক্রিম |
| FOOD | Dried fish (shutki) | 18 | 24 | dried fish, shutki, শুঁটকি, শুটকি |
| FOOD | Jackfruit | 16 | 20 | jackfruit, কাঁঠাল |
| FOOD | Banana | 14 | 15 | banana |
| FOOD | Shrimp | 14 | 14 | prawn, shrimp, চিংড়ি |
| FOOD | Bamboo chicken | 13 | 14 | bamboo chicken, বাঁশ মুরগি, ব্যাম্বু চিকেন |
| FOOD | Coffee | 12 | 14 | কফি |
| FOOD | Peanuts (badam) | 12 | 14 | peanut, বাদাম |
| FOOD | Pickle | 12 | 12 | pickle |
| FOOD | Biryani | 11 | 13 | biriyani, biryani, kacchi, বিরিয়ানি |
| FOOD | Jhal muri | 11 | 11 | jhal muri, jhalmuri, ঝালমুড়ি |
| FOOD | Kulfi | 11 | 11 | kulfi, kulphi, কুলফি |
| FOOD | Lobster | 11 | 12 | lobster, লবস্টার |
| FOOD | Crab fry | 9 | 9 | crab fry, কাঁকড়া ফ্রাই, কাঁকড়া ভাজা |
| FOOD | Pineapple | 9 | 9 | pineapple, আনারস |
| FOOD | Fast food and pizza | 7 | 9 | fast food, pizza |
| FOOD | Hilsa (ilish) | 6 | 10 | hilsa, ইলিশ |
| FOOD | Hog plum (amra) | 6 | 8 | আমড়া |
| FOOD | Malai (kulfi malai, malai cha) | 6 | 7 | malai, মালাই |
| FOOD | Papaya | 6 | 6 | papaya, পেঁপে |
| FOOD | Dal | 5 | 5 | dal |
| FOOD | Date palm juice | 5 | 6 | date palm juice, khejurer rosh, খেজুরের রস |
| FOOD | Roasted corn | 5 | 7 | corn, ভুট্টা |
| FOOD | Beef | 4 | 4 | beef |
| FOOD | Bhorta | 4 | 4 | ভর্তা |
| FOOD | Kabab | 4 | 4 | kabab, kebab, কাবাব |
| FOOD | Kotkoti (Mahasthan sweet) | 4 | 5 | kotkoti, কটকটি |
| FOOD | Rupchanda (pomfret) | 4 | 6 | rupchanda, রূপচাঁদা |
| FOOD | Sugarcane juice | 4 | 4 | sugarcane juice, আখের রস |
| FOOD | Doi (curd) | 3 | 3 | দই, মহিষের দুধের দই |
| FOOD | Honey | 3 | 3 | honey |
| FOOD | Khichuri | 3 | 3 | khichuri, খিচুড়ি |
| FOOD | Seven-layer tea | 3 | 3 | seven layer tea, seven-layer tea |
| FOOD | Balish mishti (Netrokona) | 2 | 2 | বালিশ মিষ্টি |
| FOOD | Chanachur | 2 | 2 | chanachur |
| FOOD | Duck curry | 2 | 2 | duck curry |
| FOOD | Ghol (buttermilk) | 2 | 3 | ঘোল |
| FOOD | Hill food (pahari khabar) | 2 | 2 | পাহাড়ি খাবার |
| FOOD | Kachagolla | 2 | 4 | kachagolla |
| FOOD | Milk tea | 2 | 2 | milk tea |
| FOOD | Paan | 2 | 2 | paan, rongila pan |
| FOOD | Pitha | 2 | 2 | পিঠা |
| FOOD | Squid | 2 | 2 | squid |
| FOOD | Badam cha | 1 | 1 | badam cha |
| FOOD | Lemon sherbet | 1 | 2 | লেবুর শরবত |
| FOOD | Loitta fish | 1 | 1 | লইট্টা |
| FOOD | Mezbani | 1 | 1 | মেজবানি |
| FOOD | Rasmalai | 1 | 2 | রসমালাই |
| ACTIVITY | Picnic | 435 | 520 | picnic, পিকনিক |
| ACTIVITY | Boat ride | 359 | 411 | boat ride, boat trip, boating, নৌকা ভ্রমণ, নৌকা ভ্রমন, নৌকাভ্রমণ |
| ACTIVITY | Trekking and hiking | 311 | 461 | hike, hiking, trek, trekking, ট্রেকিং, হাইকিং |
| ACTIVITY | Swimming | 151 | 166 | swimming, সাঁতার |
| ACTIVITY | Kayaking | 83 | 111 | kayak, kayaking, কায়াক, কায়াকিং |
| ACTIVITY | Speedboat ride | 71 | 79 | speed boat, speedboat, স্পিড বোট, স্পিডবোট |
| ACTIVITY | Shopping | 57 | 60 | shopping, কেনাকাটা |
| ACTIVITY | Camping | 52 | 59 | camping, ক্যাম্পিং, তাঁবু |
| ACTIVITY | Sunset watching | 51 | 51 | watch the sunset, watching the sunset, সূর্যাস্ত দেখা |
| ACTIVITY | Horse riding | 38 | 39 | horse ride, horse riding |
| ACTIVITY | Bird watching | 28 | 32 | bird watching, birdwatching, পাখি দেখা |
| ACTIVITY | Cycling | 17 | 17 | bicycle, cycling |
| ACTIVITY | Parasailing | 14 | 14 | parasailing, প্যারাসেইলিং |
| ACTIVITY | Bamboo raft ride | 10 | 11 | bamboo raft, raft ride, বাঁশের ভেলা |
| ACTIVITY | River cruise | 10 | 11 | cruise |
| ACTIVITY | Cable car | 9 | 9 | cable car, ক্যাবল কার |
| ACTIVITY | Jet ski | 8 | 8 | jet ski, জেট স্কি |
| ACCESS | CNG auto-rickshaw | 229 | 302 | cng, সিএনজি |
| ACCESS | Engine boat (trawler) | 58 | 88 | engine boat, trawler, ইঞ্জিন নৌকা, ট্রলার |
| ACCESS | Chander gari (jeep) | 31 | 37 | chander gari, jeep ride, চাঁদের গাড়ি |
| ACCESS | Launch | 20 | 41 | launch ghat, লঞ্চ |

## Notes

- 0 accepted open-set place spelling(s) (unlisted_place_candidates.csv)
- gazetteer of 178 known names (corpus + geography + 3.1 anchors)
- 153 reviewed Bangla spelling(s) of those names (place_names_bn.csv)
- 173 reviewed food / activity / transport spelling(s) (food_activity_lexicon.csv)

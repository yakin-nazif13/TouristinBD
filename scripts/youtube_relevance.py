"""Keep only the YouTube comments that say something about the place.

A comment under a travel video is often about the video, not the place:
"সুন্দর ভিডিও ভাই", "which camera do you use?", "subscribe to my channel",
a greeting, a prayer, or a question to the vlogger ("কিভাবে যাবো?"). Those
carry no traveller experience, so in the review corpus they would inflate
review counts, add quotes that say nothing and pull topics towards "nice video".

Each comment gets one label, by fixed word lists in Bangla, Banglish and
English (no AI, so the same comment always gets the same label):

    about_place   kept. Either the writer says they went ("গিয়েছিলাম",
                  "ghure aslam", "we visited"), or it describes the place
                  ("জায়গাটা অসাধারণ", "beautiful lake") or states a fact about
                  it with a number ("৫০ টাকা টিকেট").
    question      dropped. Asks something (a "?" or "কিভাবে", "kivabe",
                  "জানাবেন") and gives no experience of its own.
    about_video   dropped. Talks about the video, the vlogger or the channel.
    off_topic     dropped. Nothing about the place or travel at all.

Two known limits, stated in the Phase 2 report as well:
  * travellers' questions are real information needs (ticket, parking, safety)
    but are not reviews, so they are dropped here; they stay listed with their
    label in data/youtube_relevance.csv;
  * a comment is filed under the place that was searched for, so one that
    describes another place shown in the same video is kept under the
    searched place.

Raw batch files are never edited: Phase 2 applies this when it builds
processed_reviews.csv, so the decision can be changed and re-run at any time.

    .venv/bin/python scripts/youtube_relevance.py "text of a comment"
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from language_id import normalize_bangla  # noqa: E402

KEEP = "about_place"
LABELS = (KEEP, "question", "about_video", "off_topic")

# Bangla has no spaces inside a word but attaches endings to it, so a word list
# is matched on whole words, optionally followed by a common ending
# (জায়গা -> জায়গাটা, জায়গায়; পার্ক -> পার্কে). Plain substrings would be
# wrong: "গিয়েছিল" (it went) sits inside "গিয়েছিলেন" (did you go?), "ভালো"
# inside "ভালোবাসা" (love) and "বিচ" (beach) inside "বিচার" (judgement).
BN_LETTER = "[ঀ-৿‌‍]"
ENDING = "(?:টা|টি|টার|টির|টাকে|টাতে|টাও|টিও|গুলো|গুলি|গুলোর|গুলোতে|য়|য়ে|র|ের|ে|তে|ও|ই|কে)?"


def _bn(words: str, endings: bool = True) -> re.Pattern:
    stems = sorted({normalize_bangla(w).replace("_", " ") for w in words.split()}, key=len, reverse=True)
    body = "|".join(re.escape(s).replace(r"\ ", r"\s+") for s in stems)
    return re.compile(f"(?<!{BN_LETTER})(?:{body}){ENDING if endings else ''}(?!{BN_LETTER})")


def _latin(words: str) -> re.Pattern:
    alternatives = sorted({re.escape(w).replace("_", r"\s+") for w in words.split()}, key=len, reverse=True)
    return re.compile(r"(?<![a-z])(?:" + "|".join(alternatives) + r")(?![a-z])", re.IGNORECASE)


# The writer went there (first person). Second person ("গিয়েছিলেন", "you went")
# is left out on purpose: that is a question to the vlogger. A bare "গেলাম" /
# "gelam" is left out too: it is mostly a helper verb ("হয়ে গেলাম", "pore gelam").
VISIT = [_bn(
    "গিয়েছি গিয়েছিলাম গিয়েছিলো গিয়েছিল গিয়েছিলেম গেছি গেছিলাম গেসিলাম গেসি গেছিলো গিয়ে_এসেছি "
    "ঘুরে_আসলাম ঘুরে_এসেছি ঘুরে_আসছি ঘুরে_এলাম ঘুরেছি ঘুরছি ঘুরেছিলাম ঘুরলাম এসেছিলাম আসছিলাম "
    "ঘুরতে_গেলাম ঘুরতে_গিয়েছিলাম বেড়াতে_গেলাম দেখতে_গেলাম দেখে_আসলাম দেখে_এসেছি দেখে_এলাম থেকেছি "
    "যাওয়ার_সুযোগ যাওয়ার_সুভাগ্য সুযোগ_হয়েছিল সুযোগ_হয়েছে যাওয়া_হয়েছিল ঢুকেছিলাম গুড়ে_আইছি ঘুরে_আইছি",
    endings=False), _latin(
    "giyechi giyechilam giyesilam giyesi giyeslam giyechhi gechi gechhi gechilam gesilam gesi "
    "ghure_aslam ghure_ashlam ghure_elam ghurechi ghurse ghursi ghurechilam ghurlam aschilam eshechilam "
    "ghurte_gelam ghurte_giyechilam dekhte_gelam jaoa_hoye_chilo jawa_hoyechilo "
    "visited i_visit we_visit i_went we_went went_there been_there was_there were_there was_here "
    "have_been has_been i_stayed we_stayed stayed_at my_visit our_visit last_visit")]

# A word for the place, and a word that judges it: together they describe the place.
PLACE_NOUN = [_bn(
    "জায়গা যায়গা জাগা যায়গা জাগা স্থান পরিবেশ প্রকৃতি দৃশ্য জাদুঘর মিউজিয়াম পার্ক উদ্যান লেক হ্রদ পাহাড় টিলা সৈকত বিচ "
    "নদী ঝর্না ঝরনা ঝর্ণা বাগান দুর্গ কেল্লা প্রাসাদ মন্দির মসজিদ রিসোর্ট হোটেল রাস্তা জমিদার_বাড়ি "
    "বাড়িটি ভবন চিড়িয়াখানা দ্বীপ জঙ্গল সমুদ্র সৌন্দর্য"), _latin(
    "place places spot location area park lake hill hills beach sea river waterfall garden fort palace "
    "museum temple mosque resort hotel view nature scenery island forest zoo road "
    "jayga jaiga jayega jaygata jagha poribesh prokriti pahar nodi drissho uddan udyan")]
STRONG_JUDGEMENT = [_bn(
    "সুন্দর অসাধারণ চমৎকার মনোরম দারুণ দারুন অপূর্ব মুগ্ধ নোংরা খারাপ বাজে ভিড় নিরাপদ শান্ত "
    "মনমুগ্ধকর অপরূপ পরিষ্কার নয়নাভিরাম ভয়ংকর বিপজ্জনক অসম্ভব_সুন্দর", endings=False), _latin(
    "beautiful stunning amazing awesome lovely wonderful peaceful clean dirty crowded bad worst best "
    "safe calm pretty gorgeous breathtaking serenity tranquility "
    "sundor shundor sundar osadharon oshadharon darun chomotkar nongra kharap baje")]
# "ভালো লাগলো" under a video is nearly always about the video, so these count
# only when the comment does not mention the video at all.
WEAK_JUDGEMENT = [_bn("ভালো ভাল ভালোই ভালই", endings=False), _latin("nice good great valo bhalo balo")]

# A fact with a number: a price, a ticket, a fare ("৫০ টাকা", "50 tk").
DIGIT = "[0-9০-৯]"
FACT = [re.compile(DIGIT + "+\\s*(?:টাকা|৳)|(?:টিকিট|টিকেট|ভাড়া)[^?]{0,20}" + DIGIT),
        re.compile(DIGIT + r"+\s*(?:tk|taka|bdt)(?![a-z])|ticket[^?]{0,20}" + DIGIT, re.IGNORECASE)]

VIDEO = [_bn(
    "ভিডিও ভিড়িও ভিডিওটি ভ্লগ ব্লগ চ্যানেল সাবস্ক্রাইব সাবস্ক্রাইবার উপস্থাপনা উপস্থাপন উচ্চারণ "
    "ভয়েস ক্যামেরা এডিট ইউটিউব ক্যাপশন লাইক কমেন্ট"), _latin(
    "video videos vidio vdo vedio vlog vlogs vlogger blog channel subscribe subscriber subscribers "
    "views editing edit apps camera voice youtube youtuber caption keep_it_up full_watch")]

# A question to the vlogger or other viewers. "নাকি" ends many questions that
# carry no question mark ("৫০০ টাকার ভিতর ৫টা রাইড নাকি নির্দিষ্ট আছে").
QUESTION = [_bn(
    "কিভাবে কীভাবে কি_ভাবে কোথায় কোথা কোন_দিকে কবে কয়টা কয়টায় কতক্ষণ কত_টাকা কতো_টাকা কত_খরচ "
    "জানাবেন জানালে বলবেন বলেন_প্লিজ প্লিজ যাওয়া_যাবে যাবে_কি যায়_কি আছে_কি লাগবে_কি পারবো_কি "
    "নাকি নাকী তাহলে_কি দিতে_হয়_কি", endings=False), _latin(
    "kivabe kibhabe kibabe ki_vabe ki_bhabe kothay kothai kobe koyta koto_tk koto_taka koto_khoroch "
    "janaben janale bolben plz pls please naki "
    "how_to how_can how_much how_many where_is where_can what_is is_there are_there can_i can_we")]


def _any(patterns: list[re.Pattern], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def classify(text: str, place_spellings: list[str] | None = None) -> tuple[str, str]:
    """(label, reason) for one comment. `place_spellings` are the place's own names."""
    t = normalize_bangla(text or "")
    low = t.lower()
    video = _any(VIDEO, low)
    question = "?" in t or "？" in t or _any(QUESTION, low)
    judged = _any(STRONG_JUDGEMENT, low) or (not video and _any(WEAK_JUDGEMENT, low))
    noun = _any(PLACE_NOUN, low)
    named = any(s and normalize_bangla(s).lower() in low for s in (place_spellings or []))

    if _any(VISIT, low):
        return KEEP, "the writer says they went there"
    # Under a video, "সুন্দর" next to the place's name usually praises the video
    # ("সুন্দর ভিডিও ভাই, আমার বাসার পাশেই আহসান মঞ্জিল"), so a comment that
    # mentions the video needs a word for the place itself, not just its name.
    if judged and (noun or (named and not video)) and not question:
        return KEEP, "describes the place"
    if _any(FACT, low) and not question:
        return KEEP, "states a fact about the place (price, fare or time)"
    if question:
        return "question", "asks a question and gives no experience"
    if video:
        return "about_video", "about the video, the vlogger or the channel"
    return "off_topic", "nothing about the place or travelling there"


def place_spellings(data_dir: Path) -> dict[str, list[str]]:
    """Every place's own names: its final name, the parts around a bracket, its
    aliases and its reviewed Bangla names (data/place_names.csv, place_names_bn.csv)."""
    import pandas as pd

    names: dict[str, list[str]] = {}
    registry = data_dir / "place_names.csv"
    if not registry.exists():
        return names
    for row in pd.read_csv(registry).itertuples():
        canonical = str(row.canonical_name)
        spellings = {canonical, canonical.split("(")[0].strip()}
        if "(" in canonical:
            spellings.add(canonical.split("(", 1)[1].rstrip(") ").strip())
        spellings |= {a.strip() for a in str(row.aliases or "").split("|") if a.strip() and a.strip() != "nan"}
        names[canonical] = sorted(s for s in spellings if len(s) >= 4)
    bangla = data_dir / "place_names_bn.csv"
    if bangla.exists():
        frame = pd.read_csv(bangla)
        for row in frame[frame["decision"] == "accept"].itertuples():
            place = str(row.place).lower()
            for canonical in names:
                if canonical.lower() == place or canonical.lower().startswith(place):
                    names[canonical].append(str(row.bangla))
    return names


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(classify(arg))

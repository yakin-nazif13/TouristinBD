# Guidelines for annotators (TouristinBD research)

Thank you for helping. Your answers are the human reference that the system is measured against, so they
must be **yours alone**. You are identified only by a code (for example A2), never by name.

## Rules for every task

1. **Work alone.** Do not discuss any item with anyone until everyone has handed in. Never change an answer
   to match someone else's.
2. **No AI tools.** No ChatGPT, Gemini, Claude, Copilot or AI search summaries. AI systems are among the things
   being measured.
3. **Don't look at the project.** Do not open the TouristinBD website or its files while you work. They show
   the system's answers.
4. **Searching the web is allowed where a task says so** (Google, Google Maps, Wikipedia, YouTube), as a
   traveller would.
5. **When unsure, decide anyway** and say how sure you are or write a note. A note is never wrong.
6. Open the `.csv` files in Excel, LibreOffice or Google Sheets, fill in the empty columns, and save as CSV
   (UTF-8). Do not change the `id` column or the order of the columns.

## H1: how well known is each place? (`h1_tiers.csv`, about 25 minutes)

Each row is a place and its district. In `tier`, write one of:

| Answer | Meaning |
|---|---|
| `popular` | Everyone knows it. Many visitors; famous; on government tourism lists; many reviews online. Example: Lalbagh Fort in Dhaka. |
| `lesser_known` | It exists and is on maps or official lists, but few people go there or know it. |
| `gem` | A hidden gem: travellers do go there, but it is not on official lists, barely on maps and hard to find by searching. |
| `not_a_place` | Not a place a visitor would go to (for example a whole district, a river, or a hotel). |
| `dont_know` | You cannot tell, even after searching. |

In `sure`, write 1 (guessing), 2 (fairly sure) or 3 (certain). You may search the web: how easy a place is to
find **is** part of the answer.

## H2: is it a real place? (`h2_places.csv`, about 15 minutes)

Each row is a name the website shows as a place to visit. In `real`, write `Y` (a real place a visitor can go
to), `N` (not real, or not a place to visit) or `?` (you cannot tell). In `district`, write the district it is
in if you know it or can find it. You may search the web.

## H3: same place or not? (`h3_spellings.csv`, about 45 minutes)

Each row has two spellings, each with a sentence from a review that used it. In `same_place`, write:

| Answer | Meaning |
|---|---|
| `same` | Both spellings mean the same real place (or the same food, or the same activity). Spelling differences, Bangla and English versions, and extra words such as "beach" or "point" do not matter if it is the same thing. |
| `different` | They are different places (or things), even if the names look alike. |
| `cant_tell` | The sentences do not let you decide. |

Do not search for this task: decide from the spellings and sentences.

## H5: what is each group of reviews about? (`h5_topics.html` and `h5_topics.csv`, about 50 minutes)

Open `h5_topics.html` in a browser. Each card is a group of reviews that a computer put together, with its most
typical words and six reviews from the group. In `h5_topics.csv`, next to the card's id, write in `answer`:

| Answer | Meaning |
|---|---|
| `interest` | The reviews share a kind of experience that can be found at **several** places: for example boat rides, tea gardens, street food, trekking. |
| `single` | The reviews are mostly about **one particular place**. Write its name in `place_if_single`. |
| `noise` | No clear common theme. |
| `cant_tell` | You cannot decide. |

If a card is both (for example, boat rides, but all at one lake), choose `single`. Do not search for this task.

## Handing in

Send the filled CSV files back to the person who gave you the kit. Keep the files to yourself until everyone
has handed in.

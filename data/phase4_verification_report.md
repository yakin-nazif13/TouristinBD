# Phase 4 — Verification queue

Nothing auto-publishes (BUILD_PLAN 5.7). A high gem score decides what a
district officer sees first; only a recorded human decision makes anything
visible to the public.

- Candidates in the queue: **54**
- Publishable to the tourist side: **0**
- In the district register (everything but rejected): **54**

## States

| state | meaning | count | tourist-visible |
| --- | --- | --- | --- |
| candidate | extracted and resolved, awaiting a human decision | 54 | no |
| verified | a district officer confirmed it: promote | 0 | yes |
| limited | confirmed, but fragile or capacity-limited: publish with its caution, never suggested as somewhere to send a crowd | 0 | yes |
| rejected | a district officer rejected it | 0 | no |
| sensitive | fragile ecology, restricted area or a private/home business: don't publicise | 0 | no |

`sensitive` is not a soft rejection. The item stays in the district register
with its evidence and never reaches the tourist side — fragile ecology,
permit areas such as parts of the Chittagong Hill Tracts, and private or
home businesses. Publishing one of those is the harm this queue exists to
prevent, and a crowd cannot be un-sent.

## Audit trail

Decisions are appended to `phase4_verification_log.csv`, never overwritten: who,
when, which state and why. An item's current state is its latest entry, and
a changed mind leaves both, because a register that rewrites its own history
cannot be audited.

## Awaiting a decision

| entity | score | visibility | reviews | divisions |
| --- | --- | --- | --- | --- |
| Gangamati | 0.91 | V0 | 13 | Barishal|Khulna |
| Sardar Bari | 0.80 | V1 | 20 | Dhaka |
| Pashur | 0.75 | V1 | 10 | Chattogram|Khulna |
| Birisiri | 0.74 | V1 | 18 | Mymensingh |
| Fatrar Chor | 0.69 | V0 | 3 | Barishal |
| Nilgiri | 0.68 | V2 | 10 | Chattogram |
| Mongla | 0.68 | V2 | 52 | Khulna |
| Lalakhal | 0.67 | V2 | 38 | Sylhet |
| Mahasthangarh | 0.66 | V2 | 52 | Rajshahi |
| Sitakunda | 0.66 | V2 | 110 | Chattogram|Sylhet |
| Kaptai | 0.65 | V2 | 20 | Chattogram|Sylhet |
| Muradpur | 0.64 | V2 | 24 | Chattogram |
| Sada Matir Pahar | 0.63 | V1 | 4 | Mymensingh |
| Shashi Lodge | 0.63 | V1 | 5 | Mymensingh |
| Ahsan Manzil | 0.62 | V3 | 12 | Chattogram|Dhaka|Rangpur |
| Sundarbans | 0.60 | V3 | 90 | Barishal|Chattogram|Khulna|Mymensingh|Rangpur|Sylhet |
| Kolatoli Beach | 0.59 | V3 | 12 | Chattogram |
| Padma | 0.59 | V3 | 212 | Barishal|Chattogram|Khulna|Rajshahi|Sylhet |
| Jaflong | 0.59 | V3 | 47 | Mymensingh|Sylhet |
| Sreemangal | 0.59 | V3 | 104 | Barishal|Sylhet |


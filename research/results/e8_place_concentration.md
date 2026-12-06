# E8: are the small topics single places? (paper snapshot, pre-registered)

Snapshot `paper-ieee-2026-12-04`; 58 topics; 116 places; topic-model sources: {'google_maps': 14603, 'booking.com': 238}; 200 null samples per topic; seed 20261206.

| Scarcity cut | Reviews | H8 one-sided p | Rank-biserial | Median top-1 share, scarce vs abundant | Single-place scarce | Single-place abundant | Place-bound scarce (beyond size) | Place-bound abundant |
|---|---|---:|---:|---|---|---|---|---|
| paper min(2%, 0.5/|T|) **(primary)** | all topic-model reviews | 2.986e-09 | 0.937 | 0.901 vs 0.121 | 32/38 (0.70–0.93) | 1/20 (0.01–0.24) | 32/38 (0.70–0.93) | 1/20 (0.01–0.24) |
| paper min(2%, 0.5/|T|) | (a) Google Maps only | 2.985e-09 | 0.937 | 0.901 vs 0.121 | 32/38 (0.70–0.93) | 1/20 (0.01–0.24) | 32/38 (0.70–0.93) | 1/20 (0.01–0.24) |
| paper min(2%, 0.5/|T|) | (b) clustered only (no reassigned outliers) | 2.323e-09 | 0.942 | 0.953 vs 0.169 | 35/38 (0.79–0.97) | 1/20 (0.01–0.24) | 35/38 (0.79–0.97) | 1/20 (0.01–0.24) |
| Zhang et al. 2% | all topic-model reviews | 2.729e-05 | 0.95 | 0.76 vs 0.043 | 33/51 (0.51–0.76) | 0/7 (0.00–0.35) | 33/51 (0.51–0.76) | 0/7 (0.00–0.35) |
| Zhang et al. 2% | (a) Google Maps only | 2.341e-05 | 0.958 | 0.76 vs 0.044 | 33/51 (0.51–0.76) | 0/7 (0.00–0.35) | 33/51 (0.51–0.76) | 0/7 (0.00–0.35) |
| Zhang et al. 2% | (b) clustered only (no reassigned outliers) | 2.941e-05 | 0.944 | 0.823 vs 0.053 | 36/51 (0.57–0.81) | 0/7 (0.00–0.35) | 36/51 (0.57–0.81) | 0/7 (0.00–0.35) |

**Decision (primary analysis):** H8 holds; 32 of 38 scarce topics are place-bound beyond their size. The small topics are described as mostly place-bound.

## Per topic (primary analysis)

| Topic | Scarce | Group | Reviews | Places | Top place | Top-1 share | Null p95 | Entropy (norm.) | Place-bound |
|---:|---|---|---:|---:|---|---:|---:|---:|---|
| Bandarban Golden Temple Buddhist Heritage | yes | bangla | 23 | 1 | Buddha Dhatu Jadi (Golden Temple) | 1.00 | 0.13 | 0.00 | yes |
| Chandranath Hill Trekking and Temples | yes | bangla | 23 | 2 | Chandranath Hill | 0.96 | 0.13 | 0.26 | yes |
| Barisal Floating Guava Market Tourism | yes | bangla | 28 | 2 | Bhimruli Floating Guava Market | 0.96 | 0.11 | 0.22 | yes |
| Mujibnagar Liberation War Historic Site | yes | bangla | 29 | 1 | Mujibnagar Monument Complex | 1.00 | 0.14 | 0.00 | yes |
| Himchari hill waterfall and sea views | yes | bangla | 30 | 1 | Himchari Fountain and Hill | 1.00 | 0.13 | 0.00 | yes |
| Alutila Cave Exploration and Adventure | yes | bangla | 33 | 2 | Alutila Cave | 0.94 | 0.12 | 0.33 | yes |
| Historic Kantajew Temple Terracotta Architecture | yes | bangla | 40 | 1 | Kantajew Temple | 1.00 | 0.10 | 0.00 | yes |
| Cox's Bazar Hill and Waterfall | yes | other | 46 | 3 | Himchari Fountain and Hill | 0.96 | 0.09 | 0.19 | yes |
| Literary Heritage and Poet Memorials | yes | other | 50 | 1 | Michael Madhusudan Datta Memorial (Sagardari) | 1.00 | 0.08 | 0.00 | yes |
| Sitakunda Trekking and Hill Adventures | yes | other | 52 | 4 | Chandranath Hill | 0.94 | 0.08 | 0.20 | yes |
| Saint Martin Island Beach Tourism | yes | other | 55 | 2 | Saint Martin's Island West Beach | 0.73 | 0.09 | 0.85 | yes |
| Kantajew Temple Terracotta Heritage | yes | other | 56 | 2 | Kantajew Temple | 0.98 | 0.07 | 0.13 | yes |
| Historic Mughal Architecture and Gardens | yes | other | 58 | 2 | Lalbagh Fort | 0.98 | 0.07 | 0.13 | yes |
| Cox's Bazar Laboni Beach Point | yes | other | 61 | 2 | Laboni Point Sea Beach | 0.97 | 0.08 | 0.21 | yes |
| Remote Islands And Adventure Khums | yes | bangla | 61 | 4 | Nijhum Dwip | 0.48 | 0.08 | 0.71 | no |
| Guliakhali Sea Beach Scenic Exploration | yes | other | 63 | 4 | Guliakhali Sea Beach | 0.94 | 0.08 | 0.22 | yes |
| Sylhet Border Nature and Water Attractions | yes | other | 64 | 7 | Bichnakandi Tourist Spot | 0.81 | 0.06 | 0.41 | yes |
| Historic Dhaka Palaces and Museums | yes | other | 65 | 2 | Ahsan Manzil Museum | 0.98 | 0.08 | 0.11 | yes |
| Historic Mosque Architecture and Heritage | yes | other | 67 | 3 | Sixty Dome Mosque | 0.94 | 0.06 | 0.24 | yes |
| Ratargul Swamp Forest Boat Rides | yes | other | 68 | 2 | Ratargul Swamp Forest | 0.99 | 0.07 | 0.11 | yes |
| Floating Guava Markets And Boating | yes | other | 69 | 4 | Bhimruli Floating Guava Market | 0.83 | 0.07 | 0.40 | yes |
| Boga Lake Scenic Mountain Attraction | yes | other | 69 | 5 | Boga Lake | 0.71 | 0.07 | 0.55 | yes |
| Sylhet Border Rivers and Hills | yes | other | 70 | 4 | Jaflong Zero Point | 0.87 | 0.07 | 0.36 | yes |
| Scenic Hill Valley and Nature Exploration | yes | other | 72 | 5 | Sajek Valley | 0.93 | 0.07 | 0.21 | yes |
| Kuakata coastal scenery and sunset | yes | other | 73 | 6 | Kuakata Sea Beach | 0.82 | 0.07 | 0.38 | yes |
| Coastal Beaches And Sea Attractions | yes | bangla | 74 | 6 | Guliakhali Sea Beach | 0.34 | 0.08 | 0.73 | no |
| Chattogram Coastal Beach and Sea Attractions | yes | other | 75 | 5 | Patenga Sea Beach | 0.76 | 0.07 | 0.44 | yes |
| Wetland and Haor Nature Tours | yes | other | 76 | 5 | Tanguar Haor | 0.83 | 0.07 | 0.37 | yes |
| Urban Green Spaces and Parks | yes | other | 78 | 4 | Ramna Park | 0.78 | 0.06 | 0.49 | yes |
| Ancient Buddhist Archaeological Sites and Monasteries | yes | bangla | 78 | 2 | Shalban Bihar | 0.53 | 0.08 | 1.00 | yes |
| Historic Rabindranath Tagore Heritage Site | yes | other | 82 | 2 | Shilaidaha Rabindra Kuthibari | 0.99 | 0.06 | 0.10 | yes |
| National Parks and Nature Escapes | yes | other | 88 | 5 | Lawachara National Park | 0.58 | 0.06 | 0.54 | yes |
| Bandarban Hill Views and Clouds | yes | other | 88 | 6 | Nilachal Tourist Center | 0.51 | 0.06 | 0.63 | yes |
| National Parks and Wildlife Forests | yes | bangla | 93 | 11 | Lawachara National Park | 0.28 | 0.07 | 0.79 | no |
| North Bengal Amusement And Theme Parks | yes | other | 102 | 7 | Vinno Jogot Amusement Park | 0.31 | 0.06 | 0.83 | no |
| Sylhet Historical And Cultural Museums | yes | other | 109 | 11 | Osmani Museum | 0.47 | 0.06 | 0.54 | no |
| Historic Panam City and Sonargaon Heritage | yes | other | 116 | 3 | Panam City | 0.60 | 0.05 | 0.68 | yes |
| Sreemangal Tea Gardens and Estates | yes | other | 118 | 8 | Noor Jahan Tea Garden | 0.45 | 0.05 | 0.67 | no |
| Historic Heritage Sites and Archaeological Museums | no | bangla | 149 | 10 | Panam City | 0.28 | 0.05 | 0.77 | no |
| Historic Mosques and Architectural Heritage | no | other | 162 | 5 | Tara Masjid (Star Mosque) | 0.57 | 0.04 | 0.63 | yes |
| Bijoypur Hills and Natural Attractions | no | bangla | 162 | 51 | Dibir Haor Shapla Bil | 0.09 | 0.06 | 0.91 | no |
| Scenic Lakes and Natural Water Bodies | no | bangla | 168 | 19 | Durga Sagar | 0.15 | 0.05 | 0.83 | no |
| Historic Architectural Mosques and Heritage | no | bangla | 170 | 5 | Sixty Dome Mosque | 0.48 | 0.05 | 0.73 | no |
| General Leisure and Experience Feedback | no | other | 210 | 84 | Laboni Point Sea Beach | 0.04 | 0.04 | 0.96 | no |
| Historical Zamindar Palaces and Heritage Sites | no | bangla | 216 | 10 | Baliati Jamidar Bari | 0.19 | 0.05 | 0.86 | no |
| Ancient Archaeological Sites and Museums | no | other | 220 | 14 | Somapura Mahavihara (Paharpur) | 0.29 | 0.04 | 0.73 | no |
| Historic Landmarks and Mughal Heritage | no | bangla | 220 | 19 | Lalbagh Fort | 0.35 | 0.05 | 0.66 | no |
| Sylhet Shrines And Nature Attractions | no | other | 231 | 22 | Hazrat Shahjalal Mazar Sharif | 0.36 | 0.04 | 0.72 | no |
| Cox's Bazar Coastal Beach Destinations | no | other | 241 | 14 | Sugondha Sea Beach | 0.34 | 0.04 | 0.72 | no |
| Historic Zamindar Palaces and Rajbaris | no | other | 243 | 14 | Puthia Rajbari | 0.27 | 0.04 | 0.64 | no |
| Scenic Nature Spots and Attractions | no | other | 269 | 82 | Debotakhum | 0.04 | 0.04 | 0.95 | no |
| Scenic Spots and Historical Landmarks | no | other | 419 | 83 | Hiron Point (Nilkamal) | 0.05 | 0.03 | 0.94 | no |
| Scenic Nature and Hill Attractions | no | bangla | 564 | 86 | Naval Sea Beach | 0.05 | 0.04 | 0.93 | no |
| Hotel Stay and Staff Service | no | other | 736 | 105 | Adventure World Family Tourism Park | 0.05 | 0.03 | 0.93 | no |
| Family-Friendly Scenic and Historic Parks | no | other | 993 | 105 | Shreepur Tea Garden | 0.04 | 0.02 | 0.92 | no |
| Natural Beauty And Wildlife Exploration | no | other | 2084 | 103 | Sundarbans (Karamjal Wildlife Centre) | 0.04 | 0.02 | 0.90 | no |
| Popular Tourist Attractions and Natural Destinations | no | bangla | 2275 | 91 | Sajek Valley | 0.04 | 0.03 | 0.93 | no |
| Nature Parks and Waterfalls Exploration | no | other | 2607 | 104 | Risang Waterfall | 0.03 | 0.02 | 0.95 | no |

# E3: is a high semantic difference just smallness? (paper snapshot, pre-registered)

Snapshot `paper-ieee-2026-12-04`; 58 topics, 14,841 reviews; 200 pseudo-topics per scarce topic and null; seed 20261206.

## E3a. Spearman's rho between log(size) and SDD (58 topics, 95% bootstrap CI)

| SDD definition | rho | 95% CI |
|---|---:|---|
| ctfidf_mean | -0.427 | -0.654 to -0.166 |
| ctfidf_mean_same_group | -0.488 | -0.693 to -0.247 |
| paper_label_embedding | -0.404 | -0.602 to -0.158 |

## E3b. Size-matched nulls

| Scarcity cut | SDD | Scarce | Long-tail by rule (SDD > 0.6) | Median share of N1 pseudo-topics > 0.6 | Median share of N2 > 0.6 | Sizes where half of N1 or N2 pass | Distinct beyond size (> N1 p95) |
|---|---|---:|---:|---:|---:|---:|---:|
| paper min(2%, 0.5/|T|) | ctfidf_mean | 38 | 38 | 100% | 100% | 38 | 38 |
| paper min(2%, 0.5/|T|) | ctfidf_mean_same_group | 38 | 38 | 2% | 75% | 21 | 37 |
| Zhang et al. 2% | ctfidf_mean | 51 | 51 | 100% | 100% | 51 | 50 |
| Zhang et al. 2% | ctfidf_mean_same_group | 51 | 51 | 0% | 68% | 27 | 50 |

Topics distinct beyond their size:

- paper min(2%, 0.5/|T|), ctfidf_mean: Historic Panam City and Sonargaon Heritage; Sreemangal Tea Gardens and Estates; Sylhet Historical And Cultural Museums; National Parks and Nature Escapes; Historic Rabindranath Tagore Heritage Site; Bandarban Hill Views and Clouds; Scenic Hill Valley and Nature Exploration; Chattogram Coastal Beach and Sea Attractions; Wetland and Haor Nature Tours; Kuakata coastal scenery and sunset; Sylhet Border Rivers and Hills; Historic Dhaka Palaces and Museums; Historic Mosque Architecture and Heritage; Urban Green Spaces and Parks; Ratargul Swamp Forest Boat Rides; Floating Guava Markets And Boating; Guliakhali Sea Beach Scenic Exploration; Cox's Bazar Laboni Beach Point; Historic Mughal Architecture and Gardens; North Bengal Amusement And Theme Parks; Saint Martin Island Beach Tourism; Sylhet Border Nature and Water Attractions; Kantajew Temple Terracotta Heritage; Sitakunda Trekking and Hill Adventures; Literary Heritage and Poet Memorials; Boga Lake Scenic Mountain Attraction; Cox's Bazar Hill and Waterfall; National Parks and Wildlife Forests; Ancient Buddhist Archaeological Sites and Monasteries; Coastal Beaches And Sea Attractions; Remote Islands And Adventure Khums; Historic Kantajew Temple Terracotta Architecture; Alutila Cave Exploration and Adventure; Barisal Floating Guava Market Tourism; Mujibnagar Liberation War Historic Site; Bandarban Golden Temple Buddhist Heritage; Himchari hill waterfall and sea views; Chandranath Hill Trekking and Temples
- paper min(2%, 0.5/|T|), ctfidf_mean_same_group: Historic Panam City and Sonargaon Heritage; Sreemangal Tea Gardens and Estates; Sylhet Historical And Cultural Museums; National Parks and Nature Escapes; Historic Rabindranath Tagore Heritage Site; Bandarban Hill Views and Clouds; Scenic Hill Valley and Nature Exploration; Chattogram Coastal Beach and Sea Attractions; Wetland and Haor Nature Tours; Kuakata coastal scenery and sunset; Sylhet Border Rivers and Hills; Historic Dhaka Palaces and Museums; Historic Mosque Architecture and Heritage; Urban Green Spaces and Parks; Ratargul Swamp Forest Boat Rides; Floating Guava Markets And Boating; Guliakhali Sea Beach Scenic Exploration; Cox's Bazar Laboni Beach Point; Historic Mughal Architecture and Gardens; North Bengal Amusement And Theme Parks; Saint Martin Island Beach Tourism; Sylhet Border Nature and Water Attractions; Kantajew Temple Terracotta Heritage; Sitakunda Trekking and Hill Adventures; Literary Heritage and Poet Memorials; Boga Lake Scenic Mountain Attraction; Cox's Bazar Hill and Waterfall; National Parks and Wildlife Forests; Ancient Buddhist Archaeological Sites and Monasteries; Coastal Beaches And Sea Attractions; Remote Islands And Adventure Khums; Historic Kantajew Temple Terracotta Architecture; Alutila Cave Exploration and Adventure; Barisal Floating Guava Market Tourism; Mujibnagar Liberation War Historic Site; Bandarban Golden Temple Buddhist Heritage; Chandranath Hill Trekking and Temples
- Zhang et al. 2%, ctfidf_mean: Cox's Bazar Coastal Beach Destinations; Historic Zamindar Palaces and Rajbaris; Ancient Archaeological Sites and Museums; Sylhet Shrines And Nature Attractions; General Leisure and Experience Feedback; Historic Mosques and Architectural Heritage; Historic Panam City and Sonargaon Heritage; Sreemangal Tea Gardens and Estates; Sylhet Historical And Cultural Museums; National Parks and Nature Escapes; Scenic Nature Spots and Attractions; Historic Rabindranath Tagore Heritage Site; Bandarban Hill Views and Clouds; Scenic Hill Valley and Nature Exploration; Chattogram Coastal Beach and Sea Attractions; Wetland and Haor Nature Tours; Kuakata coastal scenery and sunset; Sylhet Border Rivers and Hills; Historic Dhaka Palaces and Museums; Historic Mosque Architecture and Heritage; Urban Green Spaces and Parks; Ratargul Swamp Forest Boat Rides; Floating Guava Markets And Boating; Guliakhali Sea Beach Scenic Exploration; Cox's Bazar Laboni Beach Point; Historic Mughal Architecture and Gardens; North Bengal Amusement And Theme Parks; Saint Martin Island Beach Tourism; Sylhet Border Nature and Water Attractions; Kantajew Temple Terracotta Heritage; Sitakunda Trekking and Hill Adventures; Literary Heritage and Poet Memorials; Boga Lake Scenic Mountain Attraction; Cox's Bazar Hill and Waterfall; Historical Zamindar Palaces and Heritage Sites; Historic Landmarks and Mughal Heritage; Historic Architectural Mosques and Heritage; Scenic Lakes and Natural Water Bodies; Historic Heritage Sites and Archaeological Museums; National Parks and Wildlife Forests; Ancient Buddhist Archaeological Sites and Monasteries; Coastal Beaches And Sea Attractions; Remote Islands And Adventure Khums; Historic Kantajew Temple Terracotta Architecture; Alutila Cave Exploration and Adventure; Barisal Floating Guava Market Tourism; Mujibnagar Liberation War Historic Site; Bandarban Golden Temple Buddhist Heritage; Himchari hill waterfall and sea views; Chandranath Hill Trekking and Temples
- Zhang et al. 2%, ctfidf_mean_same_group: Cox's Bazar Coastal Beach Destinations; Historic Zamindar Palaces and Rajbaris; Ancient Archaeological Sites and Museums; Sylhet Shrines And Nature Attractions; General Leisure and Experience Feedback; Historic Mosques and Architectural Heritage; Historic Panam City and Sonargaon Heritage; Sreemangal Tea Gardens and Estates; Sylhet Historical And Cultural Museums; National Parks and Nature Escapes; Scenic Nature Spots and Attractions; Historic Rabindranath Tagore Heritage Site; Bandarban Hill Views and Clouds; Scenic Hill Valley and Nature Exploration; Chattogram Coastal Beach and Sea Attractions; Wetland and Haor Nature Tours; Kuakata coastal scenery and sunset; Sylhet Border Rivers and Hills; Historic Dhaka Palaces and Museums; Historic Mosque Architecture and Heritage; Urban Green Spaces and Parks; Ratargul Swamp Forest Boat Rides; Floating Guava Markets And Boating; Guliakhali Sea Beach Scenic Exploration; Cox's Bazar Laboni Beach Point; Historic Mughal Architecture and Gardens; North Bengal Amusement And Theme Parks; Saint Martin Island Beach Tourism; Sylhet Border Nature and Water Attractions; Kantajew Temple Terracotta Heritage; Sitakunda Trekking and Hill Adventures; Literary Heritage and Poet Memorials; Boga Lake Scenic Mountain Attraction; Cox's Bazar Hill and Waterfall; Historical Zamindar Palaces and Heritage Sites; Historic Landmarks and Mughal Heritage; Historic Architectural Mosques and Heritage; Scenic Lakes and Natural Water Bodies; Historic Heritage Sites and Archaeological Museums; National Parks and Wildlife Forests; Ancient Buddhist Archaeological Sites and Monasteries; Coastal Beaches And Sea Attractions; Bijoypur Hills and Natural Attractions; Remote Islands And Adventure Khums; Historic Kantajew Temple Terracotta Architecture; Alutila Cave Exploration and Adventure; Barisal Floating Guava Market Tourism; Mujibnagar Liberation War Historic Site; Bandarban Golden Temple Buddhist Heritage; Chandranath Hill Trekking and Temples

## Per topic (c-TF-IDF, mean to all others)

| Topic | Group | Reviews | Real SDD | N1 mean | N1 p95 | N1 > 0.6 | N2 > 0.6 | Percentile in N1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Bandarban Golden Temple Buddhist Heritage | bangla | 23 | 0.927 | 0.883 | 0.912 | 100% | 100% | 100.0 |
| Chandranath Hill Trekking and Temples | bangla | 23 | 0.929 | 0.885 | 0.915 | 100% | 100% | 100.0 |
| Barisal Floating Guava Market Tourism | bangla | 28 | 0.944 | 0.875 | 0.904 | 100% | 100% | 100.0 |
| Mujibnagar Liberation War Historic Site | bangla | 29 | 0.928 | 0.872 | 0.9 | 100% | 100% | 100.0 |
| Himchari hill waterfall and sea views | bangla | 30 | 0.913 | 0.873 | 0.902 | 100% | 100% | 100.0 |
| Alutila Cave Exploration and Adventure | bangla | 33 | 0.937 | 0.869 | 0.899 | 100% | 100% | 100.0 |
| Historic Kantajew Temple Terracotta Architecture | bangla | 40 | 0.921 | 0.861 | 0.887 | 100% | 100% | 100.0 |
| Cox's Bazar Hill and Waterfall | other | 46 | 0.756 | 0.709 | 0.732 | 100% | 100% | 100.0 |
| Literary Heritage and Poet Memorials | other | 50 | 0.868 | 0.699 | 0.72 | 100% | 100% | 100.0 |
| Sitakunda Trekking and Hill Adventures | other | 52 | 0.791 | 0.7 | 0.722 | 100% | 100% | 100.0 |
| Saint Martin Island Beach Tourism | other | 55 | 0.831 | 0.694 | 0.714 | 100% | 100% | 100.0 |
| Kantajew Temple Terracotta Heritage | other | 56 | 0.837 | 0.693 | 0.714 | 100% | 100% | 100.0 |
| Historic Mughal Architecture and Gardens | other | 58 | 0.826 | 0.691 | 0.708 | 100% | 100% | 100.0 |
| Cox's Bazar Laboni Beach Point | other | 61 | 0.795 | 0.689 | 0.707 | 100% | 100% | 100.0 |
| Remote Islands And Adventure Khums | bangla | 61 | 0.905 | 0.844 | 0.872 | 100% | 100% | 100.0 |
| Guliakhali Sea Beach Scenic Exploration | other | 63 | 0.761 | 0.688 | 0.704 | 100% | 100% | 100.0 |
| Sylhet Border Nature and Water Attractions | other | 64 | 0.73 | 0.689 | 0.704 | 100% | 100% | 100.0 |
| Historic Dhaka Palaces and Museums | other | 65 | 0.805 | 0.685 | 0.701 | 100% | 100% | 100.0 |
| Historic Mosque Architecture and Heritage | other | 67 | 0.82 | 0.683 | 0.7 | 100% | 100% | 100.0 |
| Ratargul Swamp Forest Boat Rides | other | 68 | 0.787 | 0.684 | 0.704 | 100% | 100% | 100.0 |
| Floating Guava Markets And Boating | other | 69 | 0.871 | 0.678 | 0.694 | 100% | 100% | 100.0 |
| Boga Lake Scenic Mountain Attraction | other | 69 | 0.795 | 0.682 | 0.699 | 100% | 100% | 100.0 |
| Sylhet Border Rivers and Hills | other | 70 | 0.781 | 0.682 | 0.697 | 100% | 100% | 100.0 |
| Scenic Hill Valley and Nature Exploration | other | 72 | 0.791 | 0.679 | 0.694 | 100% | 100% | 100.0 |
| Kuakata coastal scenery and sunset | other | 73 | 0.761 | 0.68 | 0.694 | 100% | 100% | 100.0 |
| Coastal Beaches And Sea Attractions | bangla | 74 | 0.912 | 0.838 | 0.866 | 100% | 100% | 100.0 |
| Chattogram Coastal Beach and Sea Attractions | other | 75 | 0.753 | 0.679 | 0.695 | 100% | 100% | 100.0 |
| Wetland and Haor Nature Tours | other | 76 | 0.798 | 0.676 | 0.693 | 100% | 100% | 100.0 |
| Urban Green Spaces and Parks | other | 78 | 0.776 | 0.674 | 0.689 | 100% | 100% | 100.0 |
| Ancient Buddhist Archaeological Sites and Monasteries | bangla | 78 | 0.885 | 0.836 | 0.86 | 100% | 100% | 100.0 |
| Historic Rabindranath Tagore Heritage Site | other | 82 | 0.833 | 0.67 | 0.687 | 100% | 100% | 100.0 |
| National Parks and Nature Escapes | other | 88 | 0.767 | 0.669 | 0.683 | 100% | 100% | 100.0 |
| Bandarban Hill Views and Clouds | other | 88 | 0.742 | 0.67 | 0.682 | 100% | 100% | 100.0 |
| National Parks and Wildlife Forests | bangla | 93 | 0.907 | 0.83 | 0.856 | 100% | 100% | 100.0 |
| North Bengal Amusement And Theme Parks | other | 102 | 0.742 | 0.664 | 0.676 | 100% | 100% | 100.0 |
| Sylhet Historical And Cultural Museums | other | 109 | 0.837 | 0.655 | 0.666 | 100% | 100% | 100.0 |
| Historic Panam City and Sonargaon Heritage | other | 116 | 0.778 | 0.655 | 0.666 | 100% | 100% | 100.0 |
| Sreemangal Tea Gardens and Estates | other | 118 | 0.837 | 0.653 | 0.664 | 100% | 100% | 100.0 |
| Historic Heritage Sites and Archaeological Museums | bangla | 149 | 0.898 | 0.817 | 0.839 | 100% | 100% | 100.0 |
| Historic Mosques and Architectural Heritage | other | 162 | 0.81 | 0.641 | 0.65 | 100% | 100% | 100.0 |
| Bijoypur Hills and Natural Attractions | bangla | 162 | 0.659 | 0.81 | 0.83 | 100% | 100% | 0.0 |
| Scenic Lakes and Natural Water Bodies | bangla | 168 | 0.881 | 0.816 | 0.838 | 100% | 100% | 100.0 |
| Historic Architectural Mosques and Heritage | bangla | 170 | 0.899 | 0.812 | 0.835 | 100% | 100% | 100.0 |
| General Leisure and Experience Feedback | other | 210 | 0.95 | 0.628 | 0.634 | 100% | 100% | 100.0 |
| Historical Zamindar Palaces and Heritage Sites | bangla | 216 | 0.859 | 0.809 | 0.829 | 100% | 100% | 100.0 |
| Ancient Archaeological Sites and Museums | other | 220 | 0.748 | 0.632 | 0.638 | 100% | 100% | 100.0 |
| Historic Landmarks and Mughal Heritage | bangla | 220 | 0.866 | 0.807 | 0.826 | 100% | 100% | 100.0 |
| Sylhet Shrines And Nature Attractions | other | 231 | 0.738 | 0.632 | 0.638 | 100% | 100% | 100.0 |
| Cox's Bazar Coastal Beach Destinations | other | 241 | 0.747 | 0.63 | 0.636 | 100% | 100% | 100.0 |
| Historic Zamindar Palaces and Rajbaris | other | 243 | 0.751 | 0.63 | 0.636 | 100% | 100% | 100.0 |
| Scenic Nature Spots and Attractions | other | 269 | 0.793 | 0.626 | 0.632 | 100% | 100% | 100.0 |

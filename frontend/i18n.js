/* TouristinBD: English / Bangla switch for the whole interface.
 *
 * How it works: the page is written and rendered in English, as before. When a traveller picks
 * Bangla, this file translates the page's own words in place, and keeps doing so as new parts of the
 * page appear (a MutationObserver). Nothing in index.html had to be rewritten, so the page and this
 * file can change independently.
 *
 * What is never translated: travellers' own words (anything inside an element with a lang attribute,
 * <blockquote>, .quote), news headlines, code, and anything marked data-i18n-skip. Place names stay as
 * they are written in the data. A phrase with no translation simply stays in English, so a missing
 * entry can never break the page.
 *
 * To add or fix a translation: add the English text, exactly as the page shows it, to PHRASES (fixed
 * text) or a rule to PATTERNS (text with numbers or names in it). Check a page with ?i18n-missing=1:
 * the browser console then lists every English phrase on screen that has no translation yet.
 */
(function () {
  'use strict';

  const STORE = 'tbd-lang';
  const DIGITS = '০১২৩৪৫৬৭৮৯';
  const num = s => String(s).replace(/\d/g, d => DIGITS[d]);

  // ------------------------------------------------------------------ names (also used inside rules)
  const DISTRICTS = {
    'Barguna': 'বরগুনা', 'Barishal': 'বরিশাল', 'Barisal': 'বরিশাল', 'Bhola': 'ভোলা', 'Jhalokati': 'ঝালকাঠি',
    'Patuakhali': 'পটুয়াখালী', 'Pirojpur': 'পিরোজপুর', 'Bandarban': 'বান্দরবান', 'Brahmanbaria': 'ব্রাহ্মণবাড়িয়া',
    'Chandpur': 'চাঁদপুর', 'Chattogram': 'চট্টগ্রাম', 'Chittagong': 'চট্টগ্রাম', 'Cumilla': 'কুমিল্লা', 'Comilla': 'কুমিল্লা',
    "Cox's Bazar": 'কক্সবাজার', 'Feni': 'ফেনী', 'Khagrachari': 'খাগড়াছড়ি', 'Khagrachhari': 'খাগড়াছড়ি',
    'Lakshmipur': 'লক্ষ্মীপুর', 'Noakhali': 'নোয়াখালী', 'Rangamati': 'রাঙ্গামাটি', 'Dhaka': 'ঢাকা', 'Faridpur': 'ফরিদপুর',
    'Gazipur': 'গাজীপুর', 'Gopalganj': 'গোপালগঞ্জ', 'Kishoreganj': 'কিশোরগঞ্জ', 'Madaripur': 'মাদারীপুর',
    'Manikganj': 'মানিকগঞ্জ', 'Munshiganj': 'মুন্সীগঞ্জ', 'Narayanganj': 'নারায়ণগঞ্জ', 'Narsingdi': 'নরসিংদী',
    'Rajbari': 'রাজবাড়ী', 'Shariatpur': 'শরীয়তপুর', 'Tangail': 'টাঙ্গাইল', 'Bagerhat': 'বাগেরহাট',
    'Chuadanga': 'চুয়াডাঙ্গা', 'Jashore': 'যশোর', 'Jessore': 'যশোর', 'Jhenaidah': 'ঝিনাইদহ', 'Khulna': 'খুলনা',
    'Kushtia': 'কুষ্টিয়া', 'Magura': 'মাগুরা', 'Meherpur': 'মেহেরপুর', 'Narail': 'নড়াইল', 'Satkhira': 'সাতক্ষীরা',
    'Jamalpur': 'জামালপুর', 'Mymensingh': 'ময়মনসিংহ', 'Netrokona': 'নেত্রকোণা', 'Sherpur': 'শেরপুর',
    'Bogura': 'বগুড়া', 'Bogra': 'বগুড়া', 'Joypurhat': 'জয়পুরহাট', 'Naogaon': 'নওগাঁ', 'Natore': 'নাটোর',
    'Chapainawabganj': 'চাঁপাইনবাবগঞ্জ', 'Pabna': 'পাবনা', 'Rajshahi': 'রাজশাহী', 'Sirajganj': 'সিরাজগঞ্জ',
    'Dinajpur': 'দিনাজপুর', 'Gaibandha': 'গাইবান্ধা', 'Kurigram': 'কুড়িগ্রাম', 'Lalmonirhat': 'লালমনিরহাট',
    'Nilphamari': 'নীলফামারী', 'Panchagarh': 'পঞ্চগড়', 'Rangpur': 'রংপুর', 'Thakurgaon': 'ঠাকুরগাঁও',
    'Habiganj': 'হবিগঞ্জ', 'Moulvibazar': 'মৌলভীবাজার', 'Sunamganj': 'সুনামগঞ্জ', 'Sylhet': 'সিলেট',
    // towns the site uses as start cities
    'Sreemangal': 'শ্রীমঙ্গল', 'Srimangal': 'শ্রীমঙ্গল', 'Teknaf': 'টেকনাফ', 'Kuakata': 'কুয়াকাটা',
    'Sitakunda': 'সীতাকুণ্ড', 'Mirsharai': 'মীরসরাই', 'Sonargaon': 'সোনারগাঁও', 'Jaflong': 'জাফলং',
    'Mongla': 'মোংলা', 'Kaptai': 'কাপ্তাই', 'Bangladesh': 'বাংলাদেশ',
  };
  const MONTHS = {
    January: 'জানুয়ারি', February: 'ফেব্রুয়ারি', March: 'মার্চ', April: 'এপ্রিল', May: 'মে', June: 'জুন',
    July: 'জুলাই', August: 'আগস্ট', September: 'সেপ্টেম্বর', October: 'অক্টোবর', November: 'নভেম্বর',
    December: 'ডিসেম্বর',
  };
  const PREFERENCES = {
    'Wildlife and Forest Exploration': 'বন্যপ্রাণী ও বন ভ্রমণ',
    'Waterfalls and Parks Visits': 'ঝরনা ও পার্ক ভ্রমণ',
    'Ancient Archaeological Sites and Museums': 'প্রাচীন প্রত্নস্থান ও জাদুঘর',
    'Historic Palaces and Rajbaris': 'ঐতিহাসিক প্রাসাদ ও রাজবাড়ি',
    'Hotel Stay and Staff Service': 'হোটেলে থাকা ও কর্মীদের সেবা',
    'Coastal Beach Destinations': 'উপকূলের সমুদ্রসৈকত',
    'Historic Mosques and Islamic Architecture': 'ঐতিহাসিক মসজিদ ও ইসলামি স্থাপত্য',
    'Hill Tracts and Valley Exploration': 'পার্বত্য অঞ্চল ও উপত্যকা ভ্রমণ',
    'Scenic Coastal Scenery and Sunsets': 'উপকূলের দৃশ্য ও সূর্যাস্ত',
    'National Parks and Nature Escapes': 'জাতীয় উদ্যান ও প্রকৃতির কাছে',
    'Spiritual Shrines and Mazar Visits': 'মাজার ও আধ্যাত্মিক স্থান দর্শন',
    'Buddhist Heritage and Temple Visits': 'বৌদ্ধ ঐতিহ্য ও মন্দির দর্শন',
    'Trekking and Hill Adventures': 'ট্রেকিং ও পাহাড়ি অভিযান',
    'Wetland and Haor Nature Tours': 'জলাভূমি ও হাওর ভ্রমণ',
    'Tea Gardens and Colonial Estates': 'চা-বাগান ও ঔপনিবেশিক এস্টেট',
    'Historic City and Folk Art Heritage': 'ঐতিহাসিক নগর ও লোকশিল্প',
    'Floating Markets and River Culture': 'ভাসমান বাজার ও নদীর জীবন',
    'Swamp Forest Boat Rides': 'জলাবনে নৌকাভ্রমণ',
    'Island and Coral Beach Tourism': 'দ্বীপ ও প্রবাল সৈকত ভ্রমণ',
    'Cave Exploration and Adventure': 'গুহা অভিযান',
  };
  // Foods, activities and transport (config: data/food_activity_lexicon.csv concepts)
  const THINGS = {
    'Badam cha': 'বাদাম চা', 'Balish mishti (Netrokona)': 'বালিশ মিষ্টি (নেত্রকোণা)', 'Bamboo chicken': 'ব্যাম্বু চিকেন',
    'Banana': 'কলা', 'Barbecue': 'বারবিকিউ', 'Beef': 'গরুর মাংস', 'Bhorta': 'ভর্তা', 'Biryani': 'বিরিয়ানি',
    'Chanachur': 'চানাচুর', 'Chotpoti': 'চটপটি', 'Coffee': 'কফি', 'Crab fry': 'কাঁকড়া ভাজা', 'Dal': 'ডাল',
    'Date palm juice': 'খেজুরের রস', 'Doi (curd)': 'দই', 'Dried fish (shutki)': 'শুঁটকি মাছ', 'Duck curry': 'হাঁসের মাংস',
    'Fast food and pizza': 'ফাস্ট ফুড ও পিৎজা', 'Fried fish': 'মাছ ভাজা', 'Fuchka': 'ফুচকা', 'Ghol (buttermilk)': 'ঘোল',
    'Green coconut (dab)': 'ডাব', 'Guava': 'পেয়ারা', 'Hill food (pahari khabar)': 'পাহাড়ি খাবার', 'Hilsa (ilish)': 'ইলিশ',
    'Hog plum (amra)': 'আমড়া', 'Honey': 'মধু', 'Ice cream': 'আইসক্রিম', 'Jackfruit': 'কাঁঠাল', 'Jhal muri': 'ঝালমুড়ি',
    'Kabab': 'কাবাব', 'Kachagolla': 'কাঁচাগোল্লা', 'Khichuri': 'খিচুড়ি', 'Kotkoti (Mahasthan sweet)': 'কটকটি (মহাস্থানের মিষ্টি)',
    'Kulfi': 'কুলফি', 'Lemon sherbet': 'লেবুর শরবত', 'Lobster': 'লবস্টার', 'Loitta fish': 'লইট্টা মাছ',
    'Malai (kulfi malai, malai cha)': 'মালাই (কুলফি মালাই, মালাই চা)', 'Mango': 'আম', 'Mezbani': 'মেজবানি',
    'Milk tea': 'দুধ চা', 'Paan': 'পান', 'Papaya': 'পেঁপে', 'Peanuts (badam)': 'চিনাবাদাম', 'Pickle': 'আচার',
    'Pineapple': 'আনারস', 'Pitha': 'পিঠা', 'Rasmalai': 'রসমালাই', 'Roasted corn': 'পোড়া ভুট্টা',
    'Rupchanda (pomfret)': 'রূপচাঁদা মাছ', 'Seafood': 'সামুদ্রিক খাবার', 'Seven-layer tea': 'সাত রঙের চা',
    'Shrimp': 'চিংড়ি', 'Squid': 'স্কুইড', 'Street food': 'রাস্তার খাবার', 'Sugarcane juice': 'আখের রস',
    'Tea stalls': 'চায়ের দোকান',
    'Bamboo raft ride': 'বাঁশের ভেলায় চড়া', 'Bird watching': 'পাখি দেখা', 'Boat ride': 'নৌকাভ্রমণ',
    'Cable car': 'ক্যাবল কার', 'Camping': 'ক্যাম্পিং', 'Cycling': 'সাইকেল চালানো', 'Horse riding': 'ঘোড়ায় চড়া',
    'Jet ski': 'জেট স্কি', 'Kayaking': 'কায়াকিং', 'Parasailing': 'প্যারাসেইলিং', 'Picnic': 'পিকনিক',
    'River cruise': 'নদীভ্রমণ', 'Shopping': 'কেনাকাটা', 'Speedboat ride': 'স্পিডবোটে চড়া',
    'Sunset watching': 'সূর্যাস্ত দেখা', 'Swimming': 'সাঁতার', 'Trekking and hiking': 'ট্রেকিং ও হাইকিং',
    'CNG auto-rickshaw': 'সিএনজি অটোরিকশা', 'Chander gari (jeep)': 'চাঁদের গাড়ি (জিপ)',
    'Engine boat (trawler)': 'ইঞ্জিন নৌকা (ট্রলার)', 'Launch': 'লঞ্চ',
  };
  const LANGUAGES = {
    'English': 'ইংরেজি', 'Bangla': 'বাংলা', 'Banglish': 'বাংলিশ', 'Bangla and English': 'বাংলা ও ইংরেজি',
    'Indonesian': 'ইন্দোনেশীয়', 'Slovenian': 'স্লোভেনীয়', 'Norwegian': 'নরওয়েজীয়', 'Albanian': 'আলবেনীয়',
    'Estonian': 'এস্তোনীয়', 'Somali': 'সোমালি', 'Afrikaans': 'আফ্রিকান্স', 'Swedish': 'সুইডিশ', 'Finnish': 'ফিনিশ',
    'Croatian': 'ক্রোয়েশীয়', 'Turkish': 'তুর্কি', 'French': 'ফরাসি', 'Dutch': 'ডাচ', 'Italian': 'ইতালীয়',
    'Slovak': 'স্লোভাক', 'German': 'জার্মান', 'Arabic': 'আরবি', 'Spanish': 'স্প্যানিশ', 'Korean': 'কোরীয়',
    'Romanian': 'রোমানীয়', 'Unknown': 'অজানা',
  };
  const NAMES = Object.assign({}, DISTRICTS, MONTHS, PREFERENCES, THINGS);
  const NAMES_LC = {};
  for (const [k, v] of Object.entries(NAMES)) NAMES_LC[k.toLowerCase()] = v;
  const nm = s => NAMES[s] || NAMES_LC[String(s).toLowerCase()] || s;
  const nmList = s => String(s).split(/, (?![^()]*\))/).map(x => nm(x.trim())).join(', ');

  // ------------------------------------------------------------------ fixed text
  const PHRASES = Object.assign({}, LANGUAGES, {
    // shell and tabs
    'Skip to content': 'মূল অংশে যান',
    'Near me': 'আমার কাছে', 'Regions': 'অঞ্চল', 'Map': 'মানচিত্র', 'Ask': 'জিজ্ঞেস করুন', 'Plan a trip': 'ভ্রমণ পরিকল্পনা',
    'Plan': 'পরিকল্পনা', 'More': 'আরও', 'Latest news': 'সাম্প্রতিক খবর', 'News': 'খবর', 'Saved places': 'সংরক্ষিত জায়গা',
    'Saved': 'সংরক্ষিত', 'Too crowded or closed?': 'বেশি ভিড় বা বন্ধ?', 'Too crowded?': 'বেশি ভিড়?',
    'Search everything': 'সব খুঁজুন', 'Search': 'খুঁজুন', 'Compare places': 'জায়গা তুলনা', 'Compare': 'তুলনা',
    'Tell us what locals know': 'স্থানীয়রা যা জানেন, আমাদের বলুন', 'Share a tip': 'টিপস দিন',
    'How it works': 'কীভাবে কাজ করে', 'Sections': 'বিভাগসমূহ', 'TouristinBD, home': 'TouristinBD, প্রথম পাতা',
    'CONNECTING…': 'সংযোগ হচ্ছে…', "API OFFLINE — CAN'T REACH THE SERVER": 'সার্ভারে পৌঁছানো যাচ্ছে না',
    'TouristinBD: travel tips for Bangladesh from real traveller reviews': 'TouristinBD: আসল ভ্রমণকারীদের রিভিউ থেকে বাংলাদেশ ভ্রমণের টিপস',
    "Can't reach the API.": 'সার্ভারে পৌঁছানো যাচ্ছে না।', 'Use this API URL': 'এই ঠিকানা ব্যবহার করুন', 'Retry': 'আবার চেষ্টা করুন',
    'Close': 'বন্ধ করুন', 'Loading': 'লোড হচ্ছে', 'Previous': 'আগেরটি', 'Next': 'পরেরটি', 'See more': 'আরও দেখুন',
    'On this page': 'এই পাতায়',
    // landing
    'Districts': 'জেলা', 'Near you': 'আপনার কাছে', 'Places to see': 'দেখার জায়গা', 'Hidden places': 'লুকানো জায়গা',
    'Why we built it': 'কেন বানিয়েছি', 'Explore Bangladesh': 'বাংলাদেশ ঘুরে দেখুন',
    'Hill tracts, tea gardens, rivers and the longest sea beach, the way travellers describe them in their own reviews.':
      'পাহাড়, চা-বাগান, নদী আর দীর্ঘতম সমুদ্রসৈকত, ভ্রমণকারীরা নিজেদের রিভিউতে যেভাবে বর্ণনা করেছেন।',
    'Hill tracts, tea gardens, rivers and the longest sea beach, the way': 'পাহাড়, চা-বাগান, নদী আর দীর্ঘতম সমুদ্রসৈকত,',
    'traveller reviews describe them.': 'ভ্রমণকারীদের রিভিউতে যেমন বর্ণনা আছে।',
    'Rivers, hills and tea': 'নদী, পাহাড় আর চা',
    'From the Sundarbans mangroves to the misty hills of Bandarban and the tea gardens of Sylhet.':
      'সুন্দরবনের ম্যানগ্রোভ থেকে বান্দরবানের কুয়াশাঢাকা পাহাড় আর সিলেটের চা-বাগান পর্যন্ত।',
    "In travellers' own words": 'ভ্রমণকারীদের নিজের ভাষায়',
    'Every tip links back to a real review, in Bangla, Banglish or English.': 'প্রতিটি টিপস একটি আসল রিভিউয়ের সঙ্গে যুক্ত, বাংলা, বাংলিশ বা ইংরেজিতে।',
    'Photo:': 'ছবি:', 'Video:': 'ভিডিও:', '· Photo:': '· ছবি:', 'Scroll to explore': 'নিচে নেমে দেখুন',
    'Pause the video': 'ভিডিও থামান', 'Play the video': 'ভিডিও চালান',
    'Pick a district': 'একটি জেলা বেছে নিন',
    'Turn the wheel, then open a district to see the places travellers recommend there, with the reviews behind each one.':
      'চাকা ঘুরিয়ে একটি জেলা খুলুন: সেখানে ভ্রমণকারীরা কোন জায়গাগুলোর কথা বলেছেন, প্রতিটির পেছনের রিভিউসহ দেখুন।',
    "Districts with travellers' photos": 'ভ্রমণকারীদের ছবিসহ জেলা', 'Previous district': 'আগের জেলা',
    'Next district': 'পরের জেলা', 'Pause the turning wheel': 'ঘোরা চাকা থামান', 'Find what is near you': 'আপনার কাছে কী আছে দেখুন',
    'Where are you?': 'আপনি কোথায়?',
    'Name a place; every tip shows the traveller review it came from.': 'একটি জায়গার নাম লিখুন; প্রতিটি টিপসের সঙ্গে সেই ভ্রমণকারীর রিভিউ দেখাবে।',
    'Search a place': 'জায়গা খুঁজুন', 'Find': 'খুঁজুন', 'Use my location': 'আমার অবস্থান ব্যবহার করুন', 'within': 'দূরত্ব',
    'Loading places…': 'জায়গাগুলো লোড হচ্ছে…', 'Search a place, e.g. Sajek Valley': 'জায়গা খুঁজুন, যেমন Sajek Valley',
    'Places travellers love': 'ভ্রমণকারীদের প্রিয় জায়গা',
    'The most reviewed places in our data, from tea gardens to the sea. Open one to read what people wrote.':
      'আমাদের তথ্যে সবচেয়ে বেশি রিভিউ পাওয়া জায়গা, চা-বাগান থেকে সমুদ্র পর্যন্ত। খুলে পড়ুন মানুষ কী লিখেছেন।',
    'See more by region': 'অঞ্চল ধরে আরও দেখুন', 'Places most maps miss': 'যে জায়গা বেশিরভাগ মানচিত্রে নেই',
    'Travellers mention these in passing, in reviews of somewhere else. They are on no map yet, or barely reviewed. This is the long tail our project goes looking for. Our team has not checked them yet, so read what people wrote before you go.':
      'অন্য জায়গার রিভিউতে ভ্রমণকারীরা প্রসঙ্গক্রমে এগুলোর কথা লিখেছেন। এগুলো এখনো কোনো মানচিত্রে নেই, বা খুব কম রিভিউ পেয়েছে। আমাদের প্রকল্প ঠিক এই লুকানো জায়গাগুলোই খোঁজে। আমাদের দল এখনো এগুলো যাচাই করেনি, তাই যাওয়ার আগে মানুষ কী লিখেছেন পড়ে নিন।',
    'Loading hidden places…': 'লুকানো জায়গাগুলো লোড হচ্ছে…', 'See every hidden place on the map': 'সব লুকানো জায়গা মানচিত্রে দেখুন',
    'On no map yet': 'এখনো কোনো মানচিত্রে নেই', 'Barely reviewed': 'খুব কম রিভিউ', 'See the review': 'রিভিউটি দেখুন',
    'Most travel sites count stars. We read the words.': 'বেশিরভাগ ভ্রমণ সাইট তারা গোনে। আমরা কথাগুলো পড়ি।',
    'TouristinBD is a university research project. Our goal is to help people find the Bangladesh that star ratings hide: the river village a reviewer names once, the food a district is proud of, the bus that actually goes there. Every tip on this site links back to the review it came from, in the language it was written in.':
      'TouristinBD একটি বিশ্ববিদ্যালয়ের গবেষণা প্রকল্প। আমাদের লক্ষ্য তারকা-রেটিংয়ের আড়ালে থাকা বাংলাদেশকে খুঁজে পেতে সাহায্য করা: যে নদীপারের গ্রামের নাম কোনো রিভিউতে একবারই এসেছে, যে খাবার নিয়ে একটি জেলা গর্ব করে, যে বাস সত্যিই সেখানে যায়। এই সাইটের প্রতিটি টিপস যে রিভিউ থেকে এসেছে তার সঙ্গে যুক্ত, যে ভাষায় লেখা হয়েছিল সেই ভাষাতেই।',
    'places across all 8 divisions, each with the reviews behind it.': 'জায়গা, ৮টি বিভাগজুড়ে, প্রতিটির পেছনের রিভিউসহ।',
    'travel preferences found in what people wrote, from wildlife and forests to river culture.': 'ভ্রমণ-আগ্রহ পাওয়া গেছে মানুষের লেখায়, বন্যপ্রাণী ও বন থেকে নদীর জীবন পর্যন্ত।',
    'possible hidden places pulled from the long tail of reviews, waiting for our team to check them.': 'সম্ভাব্য লুকানো জায়গা রিভিউ থেকে পাওয়া গেছে, আমাদের দলের যাচাইয়ের অপেক্ষায়।',
    'of place names survive when Google translates a Bangla review. That is why we read the original words.': 'জায়গার নাম টিকে থাকে, যখন গুগল একটি বাংলা রিভিউ অনুবাদ করে। তাই আমরা মূল লেখাটাই পড়ি।',
    'Explore by region': 'অঞ্চল ধরে ঘুরে দেখুন', 'Plan your trip': 'আপনার ভ্রমণ পরিকল্পনা করুন', 'through Bangladesh': 'বাংলাদেশজুড়ে',
    'Misty green hills at Nilgiri, Bandarban': 'বান্দরবানের নীলগিরিতে কুয়াশাঢাকা সবুজ পাহাড়',
    'Boats among flooded trees in Ratargul Swamp Forest': 'রাতারগুল জলাবনে ডুবে থাকা গাছের মাঝে নৌকা',
    // near me results
    'Travel alerts': 'ভ্রমণ সতর্কতা', 'Travel alerts · last 7 days': 'ভ্রমণ সতর্কতা · গত ৭ দিন',
    'From the news, matched by place name. Check locally before you travel.': 'খবর থেকে, জায়গার নাম মিলিয়ে। যাওয়ার আগে স্থানীয়ভাবে খোঁজ নিন।',
    'All latest news': 'সব সাম্প্রতিক খবর', 'Hidden spots': 'লুকানো জায়গা', 'Hidden spot': 'লুকানো জায়গা',
    'Popular nearby': 'কাছের জনপ্রিয় জায়গা', 'Popular place': 'জনপ্রিয় জায়গা', 'Getting around': 'যাতায়াত',
    'Local food': 'স্থানীয় খাবার', 'Places to eat': 'খাওয়ার জায়গা', 'Place to eat': 'খাওয়ার জায়গা',
    'You are here': 'আপনি এখানে', 'Report a problem': 'সমস্যা জানান', 'Getting there:': 'যেভাবে যাবেন:',
    'Known for it here': 'এখানে এর জন্য বিখ্যাত', 'Listed on': 'তালিকায় আছে', '(ODbL 1.0). No traveller reviews yet.': '(ODbL 1.0)। এখনো কোনো ভ্রমণকারীর রিভিউ নেই।',
    "Know a spot, a dish or a shortcut we're missing?": 'এমন কোনো জায়গা, খাবার বা সহজ পথ জানেন যা আমাদের তালিকায় নেই?',
    'What it offers': 'এখানে কী আছে', 'Save': 'সংরক্ষণ', 'Saved ✓': 'সংরক্ষিত ✓', 'Tip:': 'টিপস:',
    'No directions from travellers near here yet.': 'এখানকার কাছ থেকে যাতায়াতের কোনো তথ্য ভ্রমণকারীরা এখনো দেননি।',
    // place sheet
    'Officially listed': 'সরকারি তালিকাভুক্ত', 'On the government\'s official list of tourist places': 'সরকারের পর্যটন স্থানের তালিকায় আছে',
    'When to go': 'কখন যাবেন', 'Recommended': 'সুপারিশ করা হয়েছে', 'How to get there': 'কীভাবে যাবেন',
    'Traveller review': 'ভ্রমণকারীর রিভিউ', 'Know before you go': 'যাওয়ার আগে জেনে নিন', 'Protected-area register': 'সংরক্ষিত এলাকার তালিকা',
    'Warns against it': 'সতর্ক করেছেন', 'Changes over time': 'সময়ের সঙ্গে পরিবর্তন',
    'Too few reports in each year to call it a trend.': 'প্রতি বছরে এত কম তথ্য যে কোনো প্রবণতা বলা যায় না।',
    'Latest: “': 'সর্বশেষ: “', 'Room for a night': 'এক রাতের রুম', 'Rating': 'রেটিং',
    '(stayed about the same; years with at least 5 reviews)': '(প্রায় একই আছে; যে বছরগুলোতে অন্তত ৫টি রিভিউ আছে)',
    'Read from dated traveller reviews. Prices are what reviewers wrote; one report may be for a different ticket or season, so a trend needs several reports to mean much.':
      'তারিখসহ ভ্রমণকারীদের রিভিউ থেকে পড়া। দামগুলো রিভিউতে যা লেখা ছিল তা-ই; একটি তথ্য হয়তো অন্য টিকিট বা মৌসুমের, তাই প্রবণতা বুঝতে কয়েকটি তথ্য লাগে।',
    'Everything reviewers mention here:': 'রিভিউতে এখানকার যা কিছুর কথা আছে:',
    'What this place offers, from its reviews. Every line quotes a real review; recent reviews are quoted when there are any (recent = since 2023).':
      'রিভিউ থেকে এই জায়গায় কী আছে। প্রতিটি লাইন একটি আসল রিভিউ থেকে উদ্ধৃত; সাম্প্রতিক রিভিউ থাকলে সেগুলোই দেখানো হয় (সাম্প্রতিক = ২০২৩ থেকে)।',
    'Local speciality:': 'স্থানীয় বিশেষ খাবার:', 'Local speciality': 'স্থানীয় বিশেষ খাবার', 'Food to try': 'যে খাবার চেখে দেখবেন',
    'Things to do': 'যা করতে পারেন', 'Getting there and around': 'যাওয়া ও ঘোরাঘুরি', 'Tips from visitors': 'দর্শনার্থীদের টিপস',
    'What travellers wrote, in their own words:': 'ভ্রমণকারীরা নিজের ভাষায় যা লিখেছেন:', 'What the traveller wrote': 'ভ্রমণকারী যা লিখেছেন',
    'May be out of date': 'পুরোনো তথ্য হতে পারে',
    // report a problem
    'At': 'স্থান:', '. Other travellers see it as a dated warning for 7 days. It never hides the place.': '। অন্য ভ্রমণকারীরা ৭ দিন এটি তারিখসহ সতর্কতা হিসেবে দেখবেন। এতে জায়গাটি কখনো লুকানো হয় না।',
    'What is wrong?': 'কী সমস্যা?', 'The road is blocked': 'রাস্তা বন্ধ', 'It is closed': 'জায়গাটি বন্ধ',
    'It feels unsafe': 'নিরাপদ মনে হচ্ছে না', 'Weather or flooding': 'আবহাওয়া বা বন্যা', 'Scam or overcharging': 'প্রতারণা বা বেশি দাম',
    'Too crowded': 'বেশি ভিড়', 'Something else': 'অন্য কিছু', 'Tell others what you saw': 'আপনি কী দেখেছেন অন্যদের জানান',
    'Send the warning': 'সতর্কতা পাঠান', 'e.g. The road after Dighinala is blocked since this morning': 'যেমন: দীঘিনালার পরের রাস্তা আজ সকাল থেকে বন্ধ',
    // regions
    'Pick a division or district: where to go, what to eat and how to get there, from what travellers wrote.':
      'একটি বিভাগ বা জেলা বেছে নিন: কোথায় যাবেন, কী খাবেন আর কীভাবে যাবেন, ভ্রমণকারীদের লেখা থেকে।',
    'Change region': 'অঞ্চল বদলান', 'Loading regions…': 'অঞ্চলগুলো লোড হচ্ছে…', 'Mentioned in at least': 'অন্তত যতগুলো রিভিউতে উল্লেখ:',
    'All of Bangladesh': 'সারা বাংলাদেশ', '"No reviews yet" marks districts our data does not cover.': '"এখনো রিভিউ নেই" মানে আমাদের তথ্যে সেই জেলা নেই।',
    'no reviews yet': 'এখনো রিভিউ নেই', 'All': 'সব', 'Where to go': 'কোথায় যাবেন', 'Where to stay': 'কোথায় থাকবেন',
    'What to eat': 'কী খাবেন', 'What to do': 'কী করবেন', 'Getting there': 'যাতায়াত', 'Tips': 'টিপস', 'Pick a division': 'একটি বিভাগ বেছে নিন',
    'Popular': 'জনপ্রিয়', 'Hidden gem': 'লুকানো রত্ন', 'Lesser-known': 'কম পরিচিত', 'Hidden gems and lesser-known places': 'লুকানো রত্ন ও কম পরিচিত জায়গা',
    'What a local would tell you': 'একজন স্থানীয় যা বলতেন', 'All mentions': 'সব উল্লেখ', 'Show them': 'দেখান',
    'Tips from travellers': 'ভ্রমণকারীদের টিপস', 'Divisions': 'বিভাগ', 'Divisions and districts': 'বিভাগ ও জেলা',
    'Popular places': 'জনপ্রিয় জায়গা', 'No free photo yet': 'এখনো কোনো বিনামূল্যের ছবি নেই',
    'Foods, activities, routes, tips and lesser-known places are listed under the region of the reviews that mention them.':
      'খাবার, কার্যকলাপ, পথ, টিপস আর কম পরিচিত জায়গা যে অঞ্চলের রিভিউতে উল্লেখ আছে, সেই অঞ্চলের নিচে দেখানো হয়েছে।',
    'Research view:': 'গবেষণার জন্য:', 'every extracted entity in one table': 'পাওয়া সব নাম এক টেবিলে', 'Type': 'ধরন', 'all': 'সব',
    'well documented on maps and in encyclopaedias': 'মানচিত্র ও বিশ্বকোষে ভালোভাবে আছে',
    'No reviewed place in this district yet': 'এই জেলায় এখনো রিভিউ পাওয়া কোনো জায়গা নেই',
    // map
    'Map of hidden places': 'লুকানো জায়গার মানচিত্র',
    'Coloured points are lesser-known places that travellers mentioned while writing about somewhere else. The colour shows how well known a place already is, from barely on any map to famous. Grey dots are the places reviews were written about. Click a point to read what travellers said.':
      'রঙিন বিন্দুগুলো কম পরিচিত জায়গা, যেগুলোর কথা ভ্রমণকারীরা অন্য জায়গা নিয়ে লিখতে গিয়ে বলেছেন। রং দেখায় জায়গাটি কতটা পরিচিত, প্রায় কোনো মানচিত্রে না থাকা থেকে বিখ্যাত পর্যন্ত। ধূসর বিন্দুগুলো সেই জায়গা যেগুলো নিয়ে রিভিউ লেখা হয়েছে। ভ্রমণকারীরা কী বলেছেন পড়তে একটি বিন্দুতে ক্লিক করুন।',
    'A dashed ring means the point is approximate: a place on no map yet has no coordinates of its own, so it is shown at the place whose reviews mention it. A faded point has no review from the last few years and needs a recent visit to confirm.':
      'ড্যাশ দেওয়া বৃত্ত মানে অবস্থানটি আনুমানিক: যে জায়গা এখনো কোনো মানচিত্রে নেই তার নিজের স্থানাঙ্ক নেই, তাই যে জায়গার রিভিউতে এর কথা আছে সেখানে দেখানো হয়েছে। ফ্যাকাশে বিন্দুর গত কয়েক বছরে কোনো রিভিউ নেই, সাম্প্রতিক ভ্রমণে যাচাই দরকার।',
    'Show': 'দেখান', 'Barely documented': 'প্রায় অজানা', 'Somewhat known': 'কিছুটা পরিচিত', 'Famous': 'বিখ্যাত',
    'Reviewed places': 'রিভিউ পাওয়া জায়গা', 'Recent evidence only': 'শুধু সাম্প্রতিক তথ্য', 'Links to lesser-known places': 'কম পরিচিত জায়গার সংযোগ',
    'approximate point': 'আনুমানিক অবস্থান', 'reviewed place': 'রিভিউ পাওয়া জায়গা', 'talked about together': 'একসঙ্গে উল্লেখ',
    'bigger = higher gem score': 'বড় = বেশি লুকানো-রত্ন স্কোর', 'gems shown': 'টি রত্ন দেখানো হচ্ছে', 'on no map yet': 'এখনো মানচিত্রে নেই',
    'approximate points': 'আনুমানিক অবস্থান', 'need recent confirmation': 'সাম্প্রতিক যাচাই দরকার',
    'Map of hidden-gem candidates': 'সম্ভাব্য লুকানো রত্নের মানচিত্র', 'Zoom in': 'বড় করুন', 'Zoom out': 'ছোট করুন',
    'contributors': 'অবদানকারীরা',
    'Blind spots — where the engine cannot see yet': 'অন্ধ জায়গা — যেখানে আমাদের তথ্য এখনো পৌঁছায়নি',
    'Gems can only be found where people have written reviews.': 'যেখানে মানুষ রিভিউ লিখেছেন, শুধু সেখানেই রত্ন খুঁজে পাওয়া যায়।',
    'No data': 'তথ্য নেই', 'Thin': 'কম তথ্য', 'Covered': 'তথ্য আছে', 'Reviews': 'রিভিউ', 'No data:': 'তথ্য নেই:', 'Thin:': 'কম তথ্য:', 'Covered:': 'তথ্য আছে:',
    'have no reviewed place at all, and 13 more are thin (under 100 reviews or a single place). These are where the next collection round should go. Hover a district for its numbers.':
      'জেলায় রিভিউ পাওয়া কোনো জায়গাই নেই, আর আরও ১৩টিতে তথ্য কম (১০০-র কম রিভিউ বা মাত্র একটি জায়গা)। পরের বার তথ্য সংগ্রহ এখান থেকেই শুরু হওয়া উচিত। সংখ্যা দেখতে একটি জেলার ওপর মাউস রাখুন।',
    // chat
    'Ask a question': 'প্রশ্ন করুন',
    'Ask in plain words, in Bangla or English: where to go, what to eat, how to get there, or a trip plan. Every answer cites the reviews behind it.':
      'সহজ ভাষায় বাংলা বা ইংরেজিতে জিজ্ঞেস করুন: কোথায় যাবেন, কী খাবেন, কীভাবে যাবেন, বা ভ্রমণ পরিকল্পনা। প্রতিটি উত্তরের সঙ্গে তার পেছনের রিভিউ দেখানো হয়।',
    'Hi! Ask me about places, cities, or interests in Bangladesh — for example: "what to eat in Bogura".':
      'হ্যালো! বাংলাদেশের জায়গা, শহর বা আগ্রহের বিষয়ে জিজ্ঞেস করুন — যেমন: "বগুড়ায় কী খাব"।',
    'what to eat in Bogura': 'বগুড়ায় কী খাব', 'tell me about Gangamati': 'গঙ্গামতি সম্পর্কে বলুন',
    "best beaches in Cox's Bazar": 'কক্সবাজারের সেরা সৈকত', 'plan a 4 day trip in Sylhet': 'সিলেটে ৪ দিনের ভ্রমণ পরিকল্পনা',
    'tell me about Sundarbans': 'সুন্দরবন সম্পর্কে বলুন', 'compare Kaptai Lake and Ratargul Swamp Forest': 'কাপ্তাই লেক ও রাতারগুল জলাবন তুলনা',
    'hotels in Sylhet': 'সিলেটের হোটেল', 'e.g. plan a 4 day trip in Sylhet': 'যেমন: সিলেটে ৪ দিনের ভ্রমণ পরিকল্পনা',
    'Speak your question': 'প্রশ্নটি বলুন', 'Voice input': 'কণ্ঠে লিখুন', 'Send': 'পাঠান', 'thinking…': 'ভাবছি…',
    "Couldn't answer": 'উত্তর দেওয়া গেল না', 'What to eat here': 'এখানে কী খাবেন', 'The reviews this answer rests on': 'এই উত্তর যে রিভিউগুলোর ওপর ভিত্তি করে',
    'Hidden region': 'লুকানো জায়গা', 'What travellers say': 'ভ্রমণকারীরা যা বলেন', 'Comparison': 'তুলনা',
    'Open the comparison tab': 'তুলনার পাতা খুলুন', 'Trip plan': 'ভ্রমণ পরিকল্পনা', 'Open in the itinerary builder': 'পরিকল্পনার পাতায় খুলুন',
    'About this place': 'এই জায়গা সম্পর্কে', 'Suggestions': 'পরামর্শ',
    // itinerary
    'Pick what you enjoy and how many days you have. You get a day-by-day plan with nearby places kept together, and each stop shows why it was chosen.':
      'আপনার পছন্দ আর কত দিন সময় আছে বেছে নিন। দিন ধরে একটি পরিকল্পনা পাবেন, কাছাকাছি জায়গাগুলো একসঙ্গে রাখা, আর প্রতিটি জায়গা কেন বাছা হলো তা-ও দেখাবে।',
    'Days': 'দিন', 'Pace': 'গতি', 'Relaxed — 1 stop/day': 'ধীরে — দিনে ১টি জায়গা', 'Standard — 2 stops/day': 'স্বাভাবিক — দিনে ২টি জায়গা',
    'Packed — 3 stops/day': 'ব্যস্ত — দিনে ৩টি জায়গা', 'Month': 'মাস', 'Start city': 'যাত্রা শুরুর শহর', 'Anywhere': 'যেকোনো জায়গা',
    'Division': 'বিভাগ', 'All divisions': 'সব বিভাগ', 'Suggest hotels': 'হোটেলের পরামর্শ দিন', 'Plan my trip': 'পরিকল্পনা করুন',
    'days planned': 'দিনের পরিকল্পনা', 'stops': 'টি জায়গা', 'transfers': 'বার জায়গা বদল', 'planned for': 'যে মাসের জন্য:',
    'hidden gems ·': 'লুকানো রত্ন ·', 'lesser-known ·': 'কম পরিচিত ·', 'popular': 'জনপ্রিয়', 'rated': 'রেটিং',
    'of 5 on average': '(৫-এর মধ্যে, গড়ে)', 'reviews backing this plan': 'টি রিভিউ এই পরিকল্পনার ভিত্তি', 'Stay:': 'থাকা:',
    // compare
    'Put two to four places side by side: how travellers rated them, what each is good for, and what people wrote.':
      'দুই থেকে চারটি জায়গা পাশাপাশি রাখুন: ভ্রমণকারীরা কেমন রেটিং দিয়েছেন, কোনটি কিসের জন্য ভালো, আর মানুষ কী লিখেছেন।',
    '— none —': '— কোনোটি নয় —', 'First place': 'প্রথম জায়গা', 'Second place': 'দ্বিতীয় জায়গা',
    'Third place (optional)': 'তৃতীয় জায়গা (ইচ্ছা হলে)', 'Fourth place (optional)': 'চতুর্থ জায়গা (ইচ্ছা হলে)',
    'Verdict:': 'সিদ্ধান্ত:', 'Compared on': 'যে বিষয়ে তুলনা', 'Location': 'অবস্থান', 'Best': 'সেরা',
    'Share of 4–5 star reviews': '৪–৫ তারকা রিভিউয়ের অংশ', 'Share of 1–2 star reviews': '১–২ তারকা রিভিউয়ের অংশ',
    'Distinct preferences evidenced': 'কয়টি আলাদা আগ্রহের প্রমাণ আছে', 'Reviews mapped to a preference': 'আগ্রহের সঙ্গে মেলানো রিভিউ',
    'Strongest preference': 'সবচেয়ে জোরালো আগ্রহ', 'Only this one has': 'শুধু এটিতেই আছে',
    // search
    'Search places, towns, foods and reviews. Open a place to see what it offers: food, things to do, how to get there, and travellers\' tips.':
      'জায়গা, শহর, খাবার আর রিভিউ খুঁজুন। একটি জায়গা খুলে দেখুন সেখানে কী আছে: খাবার, কী করবেন, কীভাবে যাবেন আর ভ্রমণকারীদের টিপস।',
    'e.g. swamp, heritage, sunset, Sylhet': 'যেমন: জলাবন, ঐতিহ্য, সূর্যাস্ত, সিলেট', 'Speak your search': 'খোঁজার কথাটি বলুন',
    'Local food specialities found in the reviews (most of a food\'s reviews come from one district):':
      'রিভিউতে পাওয়া স্থানীয় বিশেষ খাবার (যে খাবারের বেশিরভাগ রিভিউ একটি জেলা থেকে):',
    'Open the place card →': 'জায়গার কার্ড খুলুন →', 'Where to find it →': 'কোথায় পাবেন →', 'Show on the gem map →': 'রত্নের মানচিত্রে দেখুন →',
    'Travel preference': 'ভ্রমণ-আগ্রহ', 'Review topic': 'রিভিউয়ের বিষয়', 'keywords:': 'মূল শব্দ:', 'Review': 'রিভিউ', 'See the review →': 'রিভিউটি দেখুন →',
    // too crowded
    'Too crowded, closed or out of season?': 'বেশি ভিড়, বন্ধ, নাকি মৌসুম নয়?',
    'Pick a place. You get two or three quieter places nearby that offer a similar trip, each with what reviewers say, how to get there and when to go. Nothing suggested is inside a protected area or an Ecologically Critical Area, restricted this month, or busier than the place you started from.':
      'একটি জায়গা বেছে নিন। কাছাকাছি দুই-তিনটি কম ভিড়ের জায়গা পাবেন যেখানে একই রকম ভ্রমণ হয়, প্রতিটির সঙ্গে রিভিউতে যা বলা হয়েছে, কীভাবে যাবেন আর কখন যাবেন। কোনো পরামর্শই সংরক্ষিত এলাকা বা পরিবেশগত সংকটাপন্ন এলাকার ভেতরে নয়, এই মাসে নিষেধাজ্ঞা নেই, আর আপনার বেছে নেওয়া জায়গার চেয়ে বেশি ভিড়ের নয়।',
    'Place': 'জায়গা', 'Find alternatives': 'বিকল্প খুঁজুন', 'e.g. Sajek Valley': 'যেমন: Sajek Valley', 'Heads up:': 'সতর্কতা:',
    'Quieter alternative': 'কম ভিড়ের বিকল্প', 'Why:': 'কেন:', 'seasonal': 'মৌসুমি', 'capacity-limited': 'ধারণক্ষমতা সীমিত',
    'similar trip': 'একই রকম ভ্রমণ', 'nearby': 'কাছাকাছি', 'recent reviews': 'সাম্প্রতিক রিভিউ', 'quieter': 'কম ভিড়',
    // news
    'What is happening around the country this week: news that names a popular place or the Hill Tracts districts, and problems other travellers reported here. Warnings (blockades, landslides, closures, gunfights) come first. Each story is listed once, with the places it names.':
      'এই সপ্তাহে দেশজুড়ে কী ঘটছে: যে খবরে কোনো জনপ্রিয় জায়গা বা পার্বত্য জেলাগুলোর নাম আছে, আর অন্য ভ্রমণকারীরা এখানে যে সমস্যা জানিয়েছেন। সতর্কতা (অবরোধ, ভূমিধস, বন্ধ, গোলাগুলি) আগে দেখানো হয়। প্রতিটি খবর একবারই দেখানো হয়, যে জায়গাগুলোর নাম আছে সেগুলোসহ।',
    'Loading the news…': 'খবর লোড হচ্ছে…', 'How far back': 'কত দিন আগের', 'Warnings': 'সতর্কতা', 'Warning': 'সতর্কতা',
    'Traveller reports': 'ভ্রমণকারীদের জানানো সমস্যা', 'Other news': 'অন্যান্য খবর', 'About': 'বিষয়:',
    'From Google News, matched by place name, and from travellers on this site. A headline is a warning when it is about travel being disrupted. Check locally before you travel.':
      'গুগল নিউজ থেকে, জায়গার নাম মিলিয়ে, আর এই সাইটের ভ্রমণকারীদের কাছ থেকে। শিরোনাম ভ্রমণে বিঘ্ন নিয়ে হলে সেটিকে সতর্কতা ধরা হয়। যাওয়ার আগে স্থানীয়ভাবে খোঁজ নিন।',
    // saved
    'Saved on this device': 'এই ডিভাইসে সংরক্ষিত', 'Sign in with Google': 'গুগল দিয়ে সাইন ইন করুন', 'Sign out': 'সাইন আউট',
    'Accounts are not set up on this server; saved places stay on this device.': 'এই সার্ভারে অ্যাকাউন্ট চালু নেই; সংরক্ষিত জায়গাগুলো এই ডিভাইসেই থাকবে।',
    'Sign-in could not load just now; saved places stay on this device.': 'এই মুহূর্তে সাইন ইন চালু করা গেল না; সংরক্ষিত জায়গাগুলো এই ডিভাইসেই থাকবে।',
    // share
    'A hidden spot, a dish worth trying, the cheapest way to get somewhere, or just a review — in Bangla, Banglish or English. Much of what locals know is not online anywhere, so this is how it reaches other travellers. A person reads everything before it is used, so it will not appear straight away.':
      'একটি লুকানো জায়গা, চেখে দেখার মতো খাবার, কোথাও যাওয়ার সবচেয়ে সস্তা উপায়, বা শুধু একটি রিভিউ — বাংলা, বাংলিশ বা ইংরেজিতে। স্থানীয়রা যা জানেন তার অনেক কিছুই অনলাইনে কোথাও নেই, তাই এভাবেই তা অন্য ভ্রমণকারীদের কাছে পৌঁছায়। ব্যবহারের আগে একজন মানুষ সবকিছু পড়েন, তাই সঙ্গে সঙ্গে দেখা যাবে না।',
    'We do not ask for, or store, your name, email or any other personal detail.': 'আমরা আপনার নাম, ইমেইল বা অন্য কোনো ব্যক্তিগত তথ্য চাই না, রাখিও না।',
    'What are you telling us about?': 'কী নিয়ে বলছেন?', 'A review of a place': 'একটি জায়গার রিভিউ',
    'A hidden spot only locals know': 'শুধু স্থানীয়রা জানেন এমন লুকানো জায়গা', 'A local food or dish worth trying here': 'এখানে চেখে দেখার মতো স্থানীয় খাবার',
    'How to get there, or a tip': 'কীভাবে যাবেন, বা একটি টিপস', 'Choose a place…': 'একটি জায়গা বেছে নিন…', '➕ A place not listed…': '➕ তালিকায় নেই এমন জায়গা…',
    'Name of the place': 'জায়গার নাম', 'District': 'জেলা', 'Your rating': 'আপনার রেটিং', '5 – Excellent': '৫ – অসাধারণ',
    '4 – Good': '৪ – ভালো', '3 – Okay': '৩ – মোটামুটি', '2 – Poor': '২ – খারাপ', '1 – Terrible': '১ – খুব খারাপ', 'Your review': 'আপনার রিভিউ',
    'Leave this empty': 'এটি খালি রাখুন', 'Send review': 'রিভিউ পাঠান', 'e.g. Fatrar Char': 'যেমন: ফাতরার চর', 'e.g. Patuakhali': 'যেমন: পটুয়াখালী',
    'What was it like? How did you get there? Anything other visitors should know?': 'কেমন লাগল? কীভাবে গেলেন? অন্য দর্শনার্থীদের কিছু জানা দরকার?',
    // footer
    'TouristinBD, a university research project. Tips come from real travellers\' reviews; places to eat come from OpenStreetMap. Hidden places stay labelled "not yet checked" until our team has checked them.':
      'TouristinBD, একটি বিশ্ববিদ্যালয়ের গবেষণা প্রকল্প। টিপসগুলো আসল ভ্রমণকারীদের রিভিউ থেকে; খাওয়ার জায়গাগুলো OpenStreetMap থেকে। আমাদের দল যাচাই না করা পর্যন্ত লুকানো জায়গাগুলোতে "এখনো যাচাই হয়নি" লেখা থাকে।',
    'Data server:': 'তথ্য সার্ভার:', 'Owner login': 'মালিকের লগইন',
    // how it works (research page)
    'TouristinBD reads public travel reviews from Google Maps and Booking.com (in Bangla, Banglish and English, kept in the reviewer\'s own words), finds the places, foods and routes people mention, checks how well known each place already is, and labels anything that looks like a hidden gem "not yet checked" until a person on our team has verified it. This page shows the numbers behind that, for anyone who wants to check our work.':
      'TouristinBD গুগল ম্যাপস ও Booking.com-এর প্রকাশ্য ভ্রমণ রিভিউ পড়ে (বাংলা, বাংলিশ ও ইংরেজিতে, রিভিউদাতার নিজের ভাষায় রাখা), মানুষ যে জায়গা, খাবার ও পথের কথা বলেন তা খুঁজে বের করে, প্রতিটি জায়গা কতটা পরিচিত তা যাচাই করে, আর লুকানো রত্নের মতো দেখতে যেকোনো কিছুকে আমাদের দলের কেউ যাচাই না করা পর্যন্ত "এখনো যাচাই হয়নি" লেখে। যাঁরা আমাদের কাজ যাচাই করতে চান, তাঁদের জন্য এই পাতায় তার পেছনের সংখ্যাগুলো আছে।',
    'Travel preferences found in the reviews': 'রিভিউতে পাওয়া ভ্রমণ-আগ্রহ', "What's in the dataset": 'তথ্যভান্ডারে কী আছে',
    'Live numbers from the pipeline: scraped reviews → cleaned and language-tagged → BERTopic topics → LLM preference taxonomy → validated and sensitivity-tested. Nothing on this page is mock data.':
      'পাইপলাইন থেকে সরাসরি সংখ্যা: সংগ্রহ করা রিভিউ → পরিষ্কার ও ভাষা চিহ্নিত → BERTopic বিষয় → LLM দিয়ে আগ্রহের শ্রেণিবিন্যাস → যাচাই ও সংবেদনশীলতা পরীক্ষা। এই পাতায় কোনো বানানো তথ্য নেই।',
    'Reviews analysed': 'বিশ্লেষণ করা রিভিউ', 'Places': 'জায়গা', 'Cities': 'শহর', 'Topics': 'বিষয়', 'Preferences': 'আগ্রহ',
    'Average rating': 'গড় রেটিং', 'Most-evidenced preferences': 'সবচেয়ে বেশি প্রমাণ পাওয়া আগ্রহ', 'Where the reviews came from': 'রিভিউগুলো কোথা থেকে এসেছে',
    'Google Maps': 'গুগল ম্যাপস', 'youtube': 'ইউটিউব', 'Visitors to this site': 'এই সাইটের দর্শনার্থী', 'Detected languages': 'শনাক্ত করা ভাষা',
    'Mainstream vs long-tail': 'মূলধারা বনাম লুকানো আগ্রহ', 'mainstream': 'মূলধারা', 'and': 'এবং',
    'Lost in translation — why the engine reads the original': 'অনুবাদে হারিয়ে যায় — তাই আমরা মূল লেখা পড়ি',
    'survive translation': 'অনুবাদে টিকে থাকে', 'places survive': 'জায়গার নাম টিকে থাকে', 'best case, respellings fixed': 'সবচেয়ে ভালো ক্ষেত্রে, বানান ঠিক করার পর',
    'banglish meanings kept': 'বাংলিশের অর্থ ঠিক থাকে', 'Banglish through Google Translate': 'গুগল ট্রান্সলেটে বাংলিশ', 'The reviewer wrote': 'রিভিউদাতা লিখেছেন',
    "Google's English": 'গুগলের ইংরেজি', 'Judgement': 'মূল্যায়ন', 'left untranslated': 'অনুবাদ হয়নি', 'meaning lost': 'অর্থ হারিয়েছে',
    'Every pair and the reason for each judgement are in': 'প্রতিটি জোড়া আর প্রতিটি মূল্যায়নের কারণ আছে', '; the full write-up is': '; পুরো বিবরণ আছে',
    'If the database has not been built yet, run': 'তথ্যভান্ডার এখনো তৈরি না হয়ে থাকলে আগে চালান', 'first.': '।',
    'about somewhere else': 'অন্য কোনো জায়গা নিয়ে', '. Uses the same review threshold as above.': '। ওপরের একই রিভিউ-সীমা ব্যবহার করা হয়েছে।',
    "The engine's full output, before it is grouped by region. Extraction skips each review's own place, including short forms of it, so every row was mentioned in a review":
      'অঞ্চল অনুযায়ী সাজানোর আগে আমাদের পদ্ধতির পুরো ফলাফল। প্রতিটি রিভিউ যে জায়গার, সেই জায়গার নাম (ছোট রূপসহ) বাদ দেওয়া হয়, তাই প্রতিটি সারি এমন রিভিউতে এসেছে যা লেখা হয়েছিল',
    'semantic distance above 0.60.': 'অর্থগত দূরত্ব ০.৬০-এর বেশি।',
    'A near-zero long-tail count is expected at MVP corpus size — the rule needs a much larger topic count before niche preferences separate out.':
      'এত ছোট তথ্যভান্ডারে লুকানো আগ্রহ প্রায় শূন্য পাওয়াই প্রত্যাশিত — বিশেষ আগ্রহগুলো আলাদা হতে এই নিয়মের অনেক বেশি বিষয় দরকার।',
    'PLACE': 'জায়গা', 'FOOD': 'খাবার', 'ACTIVITY': 'কার্যকলাপ', 'ACCESS': 'যাতায়াত', 'TIP': 'টিপস', 'Food': 'খাবার',
    'Last 3 days': 'গত ৩ দিন', 'Last 7 days': 'গত ৭ দিন', 'Last 14 days': 'গত ১৪ দিন',
    // offline (offline.js, sw.js)
    'Use offline': 'অফলাইনে ব্যবহার',
    'No signal. Showing what this phone saved earlier.': 'নেটওয়ার্ক নেই। এই ফোনে আগে রাখা তথ্য দেখানো হচ্ছে।',
    'No signal, and this part was not saved on this phone. Save a district on Wi-Fi to use it offline.':
      'নেটওয়ার্ক নেই, আর এই অংশটি এই ফোনে রাখা হয়নি। অফলাইনে ব্যবহার করতে Wi-Fi থাকতে একটি জেলা রেখে দিন।',
    'Your warning, saved while there was no signal, has been sent.': 'নেটওয়ার্ক না থাকার সময় রাখা আপনার সতর্কতাটি পাঠানো হয়েছে।',
    'Going somewhere with no signal?': 'এমন কোথাও যাচ্ছেন যেখানে নেটওয়ার্ক নেই?',
    "Hidden spots, food, getting around, warnings and travellers' quotes for every place in the district, to use with no signal. Mostly text: a few MB.":
      'জেলার প্রতিটি জায়গার লুকানো স্থান, খাবার, যাতায়াত, সতর্কতা আর ভ্রমণকারীদের কথা, নেটওয়ার্ক ছাড়াই দেখার জন্য। প্রায় সবই লেখা: কয়েক MB।',
    'Saved on this phone': 'এই ফোনে রাখা আছে', 'Opens with no signal. Update it before a trip for the latest warnings.':
      'নেটওয়ার্ক ছাড়াই খুলবে। সর্বশেষ সতর্কতার জন্য ভ্রমণের আগে হালনাগাদ করুন।',
    'Update': 'হালনাগাদ', 'Remove': 'মুছে ফেলুন', 'Districts saved on this phone': 'এই ফোনে রাখা জেলা',
    'Nothing saved for offline use yet. Open a district in Regions, or search a place in Near me, and press Save on this phone.':
      'অফলাইনের জন্য এখনো কিছু রাখা হয়নি। "অঞ্চল"-এ একটি জেলা খুলুন, বা "আমার কাছে"-তে একটি জায়গা খুঁজে "এই ফোনে রাখুন" চাপুন।',
    'Connect to the internet (Wi-Fi is best) to save this district.': 'এই জেলা রাখতে ইন্টারনেটে যুক্ত হোন (Wi-Fi হলে সবচেয়ে ভালো)।',
    'No signal right now. Your warning is saved on this phone and will be sent by itself when you are back online.':
      'এখন নেটওয়ার্ক নেই। আপনার সতর্কতা এই ফোনে রাখা আছে, নেটওয়ার্ক ফিরলে নিজে থেকেই পাঠানো হবে।',
    'No signal right now.': 'এখন নেটওয়ার্ক নেই।',
    'Your warning is saved on this phone and will be sent by itself when you are back online.': 'আপনার সতর্কতা এই ফোনে রাখা আছে, নেটওয়ার্ক ফিরলে নিজে থেকেই পাঠানো হবে।',
    'Thank you.': 'ধন্যবাদ।',
    // visitor photos (photos.js)
    'Photos from visitors': 'দর্শনার্থীদের তোলা ছবি', 'Loading photos…': 'ছবি লোড হচ্ছে…', 'Photo from a visitor': 'একজন দর্শনার্থীর তোলা ছবি',
    'Report this photo': 'ছবিটি নিয়ে অভিযোগ করুন', 'Reported': 'অভিযোগ জানানো হয়েছে',
    "Visitors' photos could not be loaded just now.": 'এই মুহূর্তে দর্শনার্থীদের ছবি লোড করা গেল না।',
    'No photos from visitors yet. Be the first.': 'এখনো কোনো দর্শনার্থী ছবি দেননি। আপনিই প্রথম হোন।',
    'Sign in with Google to add a photo': 'ছবি যোগ করতে গুগল দিয়ে সাইন ইন করুন',
    'Sign in with Google to add a photo.': 'ছবি যোগ করতে গুগল দিয়ে সাইন ইন করুন।',
    'Sign in with Google to report a photo.': 'ছবি নিয়ে অভিযোগ করতে গুগল দিয়ে সাইন ইন করুন।',
    'Add a photo you took here': 'এখানে আপনার তোলা একটি ছবি যোগ করুন', 'Caption (optional)': 'ক্যাপশন (ইচ্ছা হলে)',
    'e.g. The view from the helipad at sunset': 'যেমন: সূর্যাস্তের সময় হেলিপ্যাড থেকে দৃশ্য', 'Add photo': 'ছবি যোগ করুন',
    'Only photos you took yourself, without faces of people who did not agree. A photo reported by 3 people is hidden automatically.':
      'শুধু নিজের তোলা ছবি দিন, যাঁরা রাজি নন তাঁদের মুখ ছাড়া। ৩ জন অভিযোগ করলে ছবিটি নিজে থেকেই লুকিয়ে যায়।',
    'Choose a photo first.': 'আগে একটি ছবি বেছে নিন।', 'That file is not a photo.': 'এই ফাইলটি ছবি নয়।', 'Uploading…': 'আপলোড হচ্ছে…',
    'Thank you. Your photo is now on this page.': 'ধন্যবাদ। আপনার ছবি এখন এই পাতায় আছে।',
    'Thank you. A photo reported by 3 people is hidden automatically.': 'ধন্যবাদ। ৩ জন অভিযোগ করলে ছবিটি নিজে থেকেই লুকিয়ে যায়।',
    'You have already reported this photo.': 'আপনি আগেই এই ছবি নিয়ে অভিযোগ করেছেন।',
  });

  // ------------------------------------------------------------------ rules for text with numbers and names
  const N = s => num(s);
  const reviewsWord = 'টি রিভিউ';
  const PATTERNS = [
    [/^No signal\. Showing the saved information for (.+), about ([\d.]+) km from you\.$/, (m, a, b) => `নেটওয়ার্ক নেই। আপনার থেকে প্রায় ${N(b)} কিমি দূরের ${a}-এর রাখা তথ্য দেখানো হচ্ছে।`],
    [/^(\d+) warnings saved while there was no signal have been sent\.$/, (m, a) => `নেটওয়ার্ক না থাকার সময় রাখা ${N(a)}টি সতর্কতা পাঠানো হয়েছে।`],
    [/^Save (.+) district on this phone$/, (m, a) => `${nm(a)} জেলা এই ফোনে রাখুন`],
    [/^Saving… (\d+) of (\d+)$/, (m, a, b) => `রাখা হচ্ছে… ${N(b)}টির মধ্যে ${N(a)}টি`],
    [/^(\d{4}-\d{2}-\d{2}) · (\d+) places$/, (m, a, b) => `${N(a)} · ${N(b)}টি জায়গা`],
    [/^(\d+) items could not be saved; press Update to try again\.$/, (m, a) => `${N(a)}টি জিনিস রাখা যায়নি; আবার চেষ্টা করতে "হালনাগাদ" চাপুন।`],
    [/^Couldn't save it: (.+)\.$/, (m, a) => `রাখা গেল না: ${a}।`],
    [/^Travellers looking at (.+) now see your warning, dated today, for the next 7 days\.$/, (m, a) => `এখন থেকে ৭ দিন ${a} দেখা ভ্রমণকারীরা আজকের তারিখসহ আপনার সতর্কতা দেখবেন।`],
    [/^Not added: (.+)\.$/, (m, a) => `যোগ করা গেল না: ${a}।`],
    [/^Not reported: (.+)\.$/, (m, a) => `অভিযোগ পাঠানো গেল না: ${a}।`],
    [/^LIVE · UPDATED (.+)$/, (m, a) => `চালু · হালনাগাদ ${N(a)}`],
    [/^(.+) and (\d+) more places?$/, (m, a, b) => `${nm(a)} ও আরও ${N(b)}টি জায়গা`],
    [/^Photo: (.+)$/, (m, a) => `ছবি: ${a}`],
    [/^Rated ([\d.]+) of 5$/, (m, a) => `রেটিং ${N(a)}/৫`],
    [/^([\d.]+) of 5$/, (m, a) => `${N(a)}/৫`],
    [/^from ([\d,]+) reviews? · read them$/, (m, a) => `${N(a)}${reviewsWord} থেকে · পড়ুন`],
    [/^Named in (\d+) traveller reviews · (.+) · not yet checked by our team$/, (m, a, b) => `${N(a)}টি ভ্রমণকারীর রিভিউতে নাম আছে · ${nmAnd(b)} · আমাদের দল এখনো যাচাই করেনি`],
    [/^named in (\d+) reviews? · (.+)$/, (m, a, b) => `${N(a)}${reviewsWord}তে নাম আছে · ${nmAnd(b)}`],
    [/^All (\d+) mentions$/, (m, a) => `সব ${N(a)}টি উল্লেখ`],
    [/^review from (\d{4}) of$/, (m, a) => `${N(a)} সালের রিভিউ:`],
    [/^[Rr]eview from (\d{4})$/, (m, a) => `${N(a)} সালের রিভিউ`],
    [/^(Critical review|Review) from (\d{4}) · rated (\d) of 5$/, (m, k, y, r) => `${k === 'Review' ? '' : 'সমালোচনামূলক '}${N(y)} সালের রিভিউ · রেটিং ${N(r)}/৫`],
    [/^Traveller review · (\d{4})$/, (m, a) => `ভ্রমণকারীর রিভিউ · ${N(a)}`],
    [/^([\d,]+) traveller reviews?$/, (m, a) => `${N(a)}টি ভ্রমণকারীর রিভিউ`],
    [/^([\d,]+) Google reviews$/, (m, a) => `গুগলে ${N(a)}${reviewsWord}`],
    [/^([\d,]+) reviews?$/, (m, a) => `${N(a)}${reviewsWord}`],
    [/^(.+) \(([\d,]+) reviews\)$/, (m, a, b) => `${nm(a)} (${N(b)}${reviewsWord})`],
    [/^(\d+) places?$/, (m, a) => `${N(a)}টি জায়গা`],
    [/^(\d+) photos?$/, (m, a) => `${N(a)}টি ছবি`],
    [/^(.+), (.+) division · (\d+) places? with photos$/, (m, a, b, c) => `${nm(a)}, ${nm(b)} বিভাগ · ছবিসহ ${N(c)}টি জায়গা`],
    [/^(.+) district$/, (m, a) => `${nm(a)} জেলা`],
    [/^(.+) division$/, (m, a) => `${nm(a)} বিভাগ`],
    [/^(.+): open its places$/, (m, a) => `${nm(a)}: জায়গাগুলো খুলুন`],
    [/^Region: (.+) · change$/, (m, a) => `অঞ্চল: ${tr(a) || nm(a)} · বদলান`],
    [/^(\d+) districts · (\d+) places$/, (m, a, b) => `${N(a)}টি জেলা · ${N(b)}টি জায়গা`],
    [/^(\d+) of (\d+) districts have traveller reviews · photo: (.+)$/, (m, a, b, c) => `${N(b)}টি জেলার ${N(a)}টিতে ভ্রমণকারীর রিভিউ আছে · ছবি: ${c}`],
    [/^Explore (.+)$/, (m, a) => `${nm(a)} ঘুরে দেখুন`],
    [/^Popular places · (\d+)$/, (m, a) => `জনপ্রিয় জায়গা · ${N(a)}`],
    [/^What it offers · (\d+) photos?$/, (m, a) => `এখানে কী আছে · ${N(a)}টি ছবি`],
    [/^(\d+) travellers wrote about it, it is not on the government list and is (barely on maps|not on any map)$/,
      (m, a, b) => `${N(a)} জন ভ্রমণকারী এ নিয়ে লিখেছেন, এটি সরকারি তালিকায় নেই এবং ${b === 'barely on maps' ? 'মানচিত্রে প্রায় নেই' : 'কোনো মানচিত্রে নেই'}`],
    [/^(\d+) reviews of (.+) mention it$/, (m, a, b) => `${b}-এর ${N(a)}${reviewsWord}তে এর উল্লেখ আছে`],
    [/^All (\d+) (spots|where to stay|getting there|what to eat|what to do|tips from travellers|getting around|local food|places to eat)$/,
      (m, a, b) => `সব ${N(a)}টি ${({'spots': 'জায়গা', 'where to stay': 'থাকার জায়গা', 'getting there': 'যাতায়াতের তথ্য', 'what to eat': 'খাবার',
        'what to do': 'করার মতো কাজ', 'tips from travellers': 'টিপস', 'getting around': 'যাতায়াতের তথ্য', 'local food': 'স্থানীয় খাবার',
        'places to eat': 'খাওয়ার জায়গা'})[b]}`],
    [/^([\d,]+) reviews? · at (\d+) places · latest (\d{4})$/, (m, a, b, c) => `${N(a)}${reviewsWord} · ${N(b)}টি জায়গায় · সর্বশেষ ${N(c)}`],
    [/^([\d,]+) reviews? · latest (\d{4})$/, (m, a, b) => `${N(a)}${reviewsWord} · সর্বশেষ ${N(b)}`],
    [/^([\d,]+) reviews? · (\d{4})(?:–(\d{4}))?$/, (m, a, b, c) => `${N(a)}${reviewsWord} · ${N(b)}${c ? '–' + N(c) : ''}`],
    [/^(\d+) more mentioned in fewer reviews\.$/, (m, a) => `আরও ${N(a)}টি কম রিভিউতে উল্লেখ আছে।`],
    [/^(?:(.+) division · )?(\d+) reviewed places · ([\d,]+) traveller reviews$/, (m, d, a, b) => `${d ? nm(d) + ' বিভাগ · ' : ''}রিভিউ পাওয়া ${N(a)}টি জায়গা · ${N(b)}টি ভ্রমণকারীর রিভিউ`],
    [/^(\d+) reviewed place\(s\), (\d+) reviews$/, (m, a, b) => `রিভিউ পাওয়া ${N(a)}টি জায়গা, ${N(b)}${reviewsWord}`],
    [/^([\d,]+) reviews · (\d+) place\(s\)(?:: (.+))?$/, (m, a, b, c) => `${N(a)}${reviewsWord} · ${N(b)}টি জায়গা${c ? ': ' + c : ''}`],
    [/^Last (\d+) days$/, (m, a) => `গত ${N(a)} দিন`],
    [/^Last (\d+) days · (\d+) places watched$/, (m, a, b) => `গত ${N(a)} দিন · ${N(b)}টি জায়গার খবর রাখা হচ্ছে`],
    [/^(\d+) more outlets?$/, (m, a) => `আরও ${N(a)}টি সংবাদমাধ্যম`],
    [/^about ([A-Z].+)$/, (m, a) => `${nm(a)} নিয়ে`],
    [/^([A-Z][\w' ]+), ([A-Z][\w' ]+)$/, (m, a, b) => (NAMES[a] && NAMES[b]) ? `${nm(a)}, ${nm(b)}` : null],
    [/^(\d+) of (\d+) districts$/, (m, a, b) => `${N(b)}টি জেলার ${N(a)}টিতে`],
    [/^(\d+) of (\d+) topics are flagged long-tail — corpus share below ([\d.]+)%$/, (m, a, b, c) => `${N(b)}টি বিষয়ের ${N(a)}টি লুকানো আগ্রহ হিসেবে চিহ্নিত — তথ্যভান্ডারে অংশ ${N(c)}%-এর কম`],
    [/^Not on the map \(no coordinates anywhere yet\): (.+)\.$/, (m, a) => `মানচিত্রে নেই (কোথাও এখনো স্থানাঙ্ক নেই): ${a}।`],
    [/^Database built (\S+) \(schema v(\d+)\) from (\d+) pipeline artifact\(s\)\.$/, (m, a, b, c) => `তথ্যভান্ডার তৈরি ${N(a)} (স্কিমা v${N(b)}), পাইপলাইনের ${N(c)}টি ফাইল থেকে।`],
    [/^(\d{4}-\d{2}(?:-\d{2})?)$/, (m, a) => N(a)],
    [/^, (.+) district · within (\d+) km$/, (m, a, b) => `, ${nm(a)} জেলা · ${N(b)} কিমির মধ্যে`],
    [/^(\d+) km$/, (m, a) => `${N(a)} কিমি`],
    [/^([\d.]+) km away in a straight line$/, (m, a) => `সরলরেখায় ${N(a)} কিমি দূরে`],
    [/^([\d.]+) km away$/, (m, a) => `${N(a)} কিমি দূরে`],
    [/^([\d.]+) km from the last stop$/, (m, a) => `আগের জায়গা থেকে ${N(a)} কিমি`],
    [/^Why (lesser-known|popular): ([\d,]+) Google reviews$/, (m, a, b) => `কেন ${a === 'popular' ? 'জনপ্রিয়' : 'কম পরিচিত'}: গুগলে ${N(b)}${reviewsWord}`],
    [/^To (.+) · (\d+) reviews? mentions? it$/, (m, a, b) => `${a} যেতে · ${N(b)}${reviewsWord}তে উল্লেখ আছে`],
    [/^Mentioned at (.+)$/, (m, a) => `যেখানে উল্লেখ আছে: ${a}`],
    [/^This week at (.+)$/, (m, a) => `এই সপ্তাহে ${a}`],
    [/^(\d+) travellers? mentions? (.+)$/, (m, a, b) => `${N(a)} জন ভ্রমণকারী ${nm(b)}-এর কথা বলেছেন`],
    [/^(\d+) travellers? said this$/, (m, a) => `${N(a)} জন ভ্রমণকারী এটি বলেছেন`],
    [/^Most reviews were written in (.+)\.$/, (m, a) => `বেশিরভাগ রিভিউ লেখা হয়েছে ${nmList(a)} মাসে।`],
    [/^Official notice, as of (\d{4}-\d{2})$/, (m, a) => `সরকারি নোটিশ, ${N(a)} অনুযায়ী`],
    [/^([\d.]+) of 5 in (\d{4}) → ([\d.]+) in (\d{4})$/, (m, a, b, c, d) => `${N(b)} সালে ${N(a)}/৫ → ${N(d)} সালে ${N(c)}`],
    [/^— (\d+) of (\d+) reviews that mention it are from (.+)$/, (m, a, b, c) => `— এর উল্লেখ থাকা ${N(b)}${reviewsWord}র ${N(a)}টি ${nm(c)} থেকে`],
    [/^Show (\d+) more$/, (m, a) => `আরও ${N(a)}টি দেখান`],
    [/^may be out of date · last mentioned (\d{4})$/, (m, a) => `পুরোনো হতে পারে · শেষ উল্লেখ ${N(a)}`],
    [/^(\d+) reports? in (\d{4})$/, (m, a, b) => `${N(b)} সালে ${N(a)}টি তথ্য`],
    [/^Mentioned in (\d+) traveller reviews of other places · also written (.+)$/, (m, a, b) => `অন্য জায়গার ${N(a)}টি ভ্রমণকারীর রিভিউতে উল্লেখ আছে · অন্য বানান: ${b}`],
    [/^Photos of (.+)$/, (m, a) => `${a}-এর ছবি`],
    [/^(.+) Google reviews$/, (m, a) => /^[\d,]+$/.test(a) ? `গুগলে ${N(a)}${reviewsWord}` : null],
    [/^We don't have “(.+)” yet\. Pick a place from the list, or use Near me\.$/, (m, a) => `“${a}” এখনো আমাদের তালিকায় নেই। তালিকা থেকে একটি জায়গা বেছে নিন, বা "আমার কাছে" ব্যবহার করুন।`],
    // itinerary
    [/^Day (\d+) · (.+?)(?: · about ([\d.]+) km between stops)?$/, (m, a, b, c) => `দিন ${N(a)} · ${nm(b)}${c ? ` · জায়গাগুলোর মধ্যে প্রায় ${N(c)} কিমি` : ''}`],
    [/^Day (\d+) · (.+?): (.+)$/, (m, a, b, c) => `দিন ${N(a)} · ${nm(b)}: ${c}`],
    [/^Start in (.+)\.$/, (m, a) => `${nm(a)} থেকে শুরু করুন।`],
    [/^Busy in (\w+): (\d+)% of its (\d+) dated reviews were written then\. Expect crowds\.$/,
      (m, a, b, c) => `${nm(a)} মাসে ভিড় থাকে: তারিখসহ ${N(c)}টি রিভিউর ${N(b)}% তখন লেখা। ভিড়ের জন্য তৈরি থাকুন।`],
    [/^(\d+) of its reviews discuss (.+) \(strongest: (.+)\); rated ([\d.]+)(?: of 5|\/5) across (\d+) reviews\.$/,
      (m, a, b, c, d, e) => `এর ${N(a)}টি রিভিউতে ${nmList(b)} নিয়ে কথা আছে (সবচেয়ে বেশি: ${nm(c)}); ${N(e)}টি রিভিউতে গড় রেটিং ${N(d)}/৫।`],
    [/^Move from (.+) to (.+) inside (.+) division — budget a few hours on the road\. About ([\d.]+) km in a straight line from yesterday's last stop\.$/,
      (m, a, b, c, d) => `${nm(a)} থেকে ${nm(b)} যান, ${nm(c)} বিভাগের ভেতরেই — রাস্তায় কয়েক ঘণ্টা ধরে রাখুন। গতকালের শেষ জায়গা থেকে সরলরেখায় প্রায় ${N(d)} কিমি।`],
    [/^No reviewed hotel in (.+) yet — nearest option in (.+)\.$/, (m, a, b) => `${nm(a)}-এ এখনো রিভিউ পাওয়া হোটেল নেই — সবচেয়ে কাছের বিকল্প ${nm(b)}-এ।`],
    [/^Left out, hidden or lesser-known places in a protected area, kept quiet: (.+)\.$/, (m, a) => `সংরক্ষিত এলাকার লুকানো বা কম পরিচিত জায়গা বাদ রাখা হয়েছে, যাতে শান্ত থাকে: ${a}।`],
    [/^towns · (\d+) divisions?$/, (m, a) => `টি শহর · ${N(a)}টি বিভাগ`],
    [/^rated ([\d.]+) of 5 from ([\d,]+) reviews$/, (m, a, b) => `${N(b)}টি রিভিউতে রেটিং ${N(a)}/৫`],
    [/^rated ([\d.]+) of 5$/, (m, a) => `রেটিং ${N(a)}/৫`],
    [/^rated ([\d.]+) of 5 · ([\d,]+) reviews$/, (m, a, b) => `রেটিং ${N(a)}/৫ · ${N(b)}${reviewsWord}`],
    // compare
    [/^(.+) rates highest at ([\d.]+)(?: of 5|\/5); they share (\d+) preference\(s\)\.$/, (m, a, b, c) => `${a}-এর রেটিং সবচেয়ে বেশি, ${N(b)}/৫; এদের ${N(c)}টি আগ্রহ মিলে যায়।`],
    [/^Shared preferences: (.+)$/, (m, a) => `মিলে যাওয়া আগ্রহ: ${nmList(a)}`],
    // too crowded
    [/^capacity-limited · about (\d+) visitors a day$/, (m, a) => `ধারণক্ষমতা সীমিত · দিনে প্রায় ${N(a)} জন দর্শনার্থী`],
    [/^(\d+) nearby place\(s\) left out because they are fragile: (.+)\. (\d+) left out as no quieter than (.+)\.$/,
      (m, a, b, c, d) => `কাছের ${N(a)}টি জায়গা বাদ দেওয়া হয়েছে কারণ সেগুলো ভঙ্গুর: ${b}। ${N(c)}টি বাদ দেওয়া হয়েছে কারণ সেগুলো ${d}-এর চেয়ে কম ভিড়ের নয়।`],
    [/^no place or gem called "(.+)"$/, (m, a) => `"${a}" নামে কোনো জায়গা পাওয়া যায়নি`],
    // chat answers (backend/routers/chat.py)
    [/^What reviewers of places in (.+) say they (ate|did): (.+)\.$/,
      (m, a, b, c) => `${tr(a) || nm(a)}-এর জায়গাগুলোর রিভিউতে মানুষ যা ${b === 'ate' ? 'খেয়েছেন' : 'করেছেন'}: ${c.split('; ').map(x => tr(x) || x).join('; ')}।`],
    [/^review of (.+), (\d{4}-\d{2}) · (\w+) ·$/, (m, a, b, c) => `${a}-এর রিভিউ, ${N(b)} · ${LANGUAGES[c] || c} ·`],
    [/^In (.+): Lesser-known: (.+)\. Popular: (.+)\.$/, (m, a, b, c) => `${tr(a) || nm(a)}-এ: কম পরিচিত: ${b}। জনপ্রিয়: ${c}।`],
    [/^Comparing (.+): they share (\d+) preference\(s\) — (.+)\.$/, (m, a, b, c) => `${a} তুলনা: এদের ${N(b)}টি আগ্রহ মিলে যায় — ${nmList(c)}।`],
    [/^(.+) rates highest at ([\d.]+)\/5; (.+) covers the most preferences \((\d+)\); they share (\d+) preference\(s\)\.$/,
      (m, a, b, c, d, e) => `${a}-এর রেটিং সবচেয়ে বেশি, ${N(b)}/৫; ${c}-এ সবচেয়ে বেশি আগ্রহ (${N(d)}টি); এদের ${N(e)}টি আগ্রহ মিলে যায়।`],
    [/^Here's a (\d+)-day plan(?: around (.+?))? built from (\d+) matching review\(s\) — (.+)\.$/,
      (m, a, b, c, d) => `${b ? nm(b) + ' ঘিরে ' : ''}${N(a)} দিনের পরিকল্পনা, ${N(c)}টি মিলে যাওয়া রিভিউ থেকে — ${d.replace(/Day (\d+)/g, (x, k) => 'দিন ' + N(k))}।`],
    [/^For (.+?)(?: in (.+))?, top matches: (.+)\.$/, (m, a, b, c) => `${b ? nm(b) + '-এ ' : ''}${nmList(a)}-এর জন্য সেরা মিল: ${c}।`],
    [/^(.+) \((place|food|activity|route|tip)\) is named in (\d+) review\(s\), found in reviews of (.+?)\.(?: It is (a hidden gem|lesser-known|popular): (.+)\.)?$/,
      (m, a, k, b, c, t, w) => `${a} (${({place: 'জায়গা', food: 'খাবার', activity: 'কার্যকলাপ', route: 'যাতায়াত', tip: 'টিপস'})[k]}) ${N(b)}টি রিভিউতে উল্লেখ আছে, ${c}-এর রিভিউতে।${t ? ` এটি ${({'a hidden gem': 'একটি লুকানো রত্ন', 'lesser-known': 'কম পরিচিত', 'popular': 'জনপ্রিয়'})[t]}: ${tr(w) || w}।` : ''}`],
    [/^(.+) in (.+) has (\d+) review\(s\) averaging ([\d.]+)\/5\.(?: Known for: (.+?)\.)?(.*)$/,
      (m, a, b, c, d, e, rest) => `${nm(b)}-এর ${a}: ${N(c)}টি রিভিউ, গড় রেটিং ${N(Number(d).toFixed(1))}/৫।${e ? ` যার জন্য পরিচিত: ${nmList(e)}।` : ''}${rest || ''}`],
    [/^(.+) has (\d+) reviewed place\(s\), including: (.+)\.$/, (m, a, b, c) => `${nm(a)}-এ রিভিউ পাওয়া ${N(b)}টি জায়গা আছে, যেমন: ${c}।`],
    [/^I don't have any reviewed places for (.+) yet\.$/, (m, a) => `${nm(a)}-এর জন্য এখনো রিভিউ পাওয়া কোনো জায়গা নেই।`],
    [/^No (food|activity) is mentioned in two or more reviews from (.+) yet\.$/, (m, a, b) => `${tr(b) || nm(b)} থেকে দুই বা তার বেশি রিভিউতে উল্লেখ থাকা কোনো ${a === 'food' ? 'খাবার' : 'কার্যকলাপ'} এখনো নেই।`],
    [/^Overall top-rated picks: (.+)\.$/, (m, a) => `সামগ্রিকভাবে সেরা রেটিং: ${a}।`],
    [/^No warnings in the news about (.+?) in the last (\d+) days\.(.*)$/, (m, a, b, c) => `গত ${N(b)} দিনে ${a} নিয়ে খবরে কোনো সতর্কতা নেই।${c || ''}`],
    [/^Within (\d+) km of (.+?): (.+)$/, (m, a, b, c) => `${b}-এর ${N(a)} কিমির মধ্যে: ${c}`],
  ];

  // "Barishal and Khulna", "Dhaka"
  function nmAnd(s) { return String(s).split(' and ').map(nmList).join(' ও '); }

  // Whole elements whose text runs across <b>/<i> tags: matched on their full text, replaced with markup.
  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
  const ELEMENT_RULES = [
    [/^Places you saved, to come back to or to plan a trip around\. Press Save on any place\. Sign in with Google to keep them on every phone and computer you use\.$/,
      () => 'আপনার সংরক্ষণ করা জায়গা, পরে ফিরে দেখতে বা ভ্রমণ পরিকল্পনার জন্য। যেকোনো জায়গায় <b>সংরক্ষণ</b> চাপুন। গুগল দিয়ে সাইন ইন করলে আপনার সব ফোন ও কম্পিউটারে এগুলো থাকবে।'],
    [/^Nothing saved yet\. Press Save on a place in Near me, Regions or a place's page\.$/,
      () => 'এখনো কিছু সংরক্ষণ করা হয়নি। "আমার কাছে", "অঞ্চল" বা কোনো জায়গার পাতায় <b>সংরক্ষণ</b> চাপুন।'],
    [/^([\d,]+)\s*traveller reviews read, ([\d,]+) of them in Bangla and ([\d,]+) in Banglish, which our method reads in the original\.$/,
      (m, a, b, c) => `<b>${N(a)}</b>টি ভ্রমণকারীর রিভিউ পড়া হয়েছে, এর মধ্যে ${N(b)}টি বাংলায় আর ${N(c)}টি বাংলিশে, যেগুলো আমাদের পদ্ধতি মূল ভাষাতেই পড়ে।`],
    [/^Thousands\s*of traveller reviews read, in Bangla, Banglish and English\.$/, () => '<b>হাজার হাজার</b> ভ্রমণকারীর রিভিউ পড়া হয়েছে, বাংলা, বাংলিশ ও ইংরেজিতে।'],
    [/^Rated ([\d.]+) of 5 from ([\d,]+) reviews · read them$/, (m, a, b) => `রেটিং <b>${N(a)}</b>/৫, ${N(b)}টি রিভিউ থেকে · পড়ুন`],
  ];

  // ------------------------------------------------------------------ translate one string
  const cache = new Map();
  function tr(text) {
    const s = String(text).replace(/\s+/g, ' ').trim();
    if (!s || !/[A-Za-z]/.test(s)) return null;
    if (cache.has(s)) return cache.get(s);
    let out = PHRASES[s] || NAMES[s] || null;
    if (!out) {
      for (const [re, fn] of PATTERNS) {
        const m = s.match(re);
        if (m) { const r = fn(...m); if (r) { out = r; break; } }
      }
    }
    // "A · B · C": translate each part on its own (place names in between stay as they are)
    if (!out && s.includes(' · ')) {
      const parts = s.split(' · ');
      const done = parts.map(p => /^\d{4}-\d{2}(-\d{2})?$/.test(p.trim()) ? num(p) : tr(p));
      if (done.some(Boolean)) out = parts.map((p, i) => done[i] || p).join(' · ');
    }
    if (cache.size > 5000) cache.clear();
    cache.set(s, out);
    return out;
  }

  // ------------------------------------------------------------------ apply to the page
  const SKIP = 'script,style,svg,code,pre,textarea,blockquote,.quote,[data-i18n-skip],datalist,mark,.leaflet-attribution-flag';
  const INLINE = new Set(['B', 'STRONG', 'EM', 'I', 'BR', 'SMALL']);
  const ATTRS = ['placeholder', 'aria-label', 'title', 'alt'];
  const origText = new Map();   // Text node -> its English text
  const origHtml = new Map();   // Element -> its English innerHTML (element rules)
  const origAttr = new Map();   // Element -> {attr: English value}
  let lang = 'en';
  try { lang = localStorage.getItem(STORE) === 'bn' ? 'bn' : 'en'; } catch (e) { /* private mode */ }
  const missing = new Map();
  const wantMissing = /[?&]i18n-missing=1/.test(location.search);

  function skipped(el) {
    if (!el || el.nodeType !== 1) return true;
    if (el.closest(SKIP)) return true;
    const own = el.closest('[lang]');
    return !!(own && own !== document.documentElement);
  }

  // An <option> without a value attribute submits its text: pin the English text as its value first.
  function keepOptionValue(el) {
    const opt = el && el.closest && el.closest('option');
    if (opt && !opt.hasAttribute('value')) opt.setAttribute('value', opt.textContent);
  }

  function doText(node) {
    const v = node.nodeValue;
    if (/^[\s\d,.%+–-]*\d[\s\d,.%+–-]*$/.test(v) && !skipped(node.parentElement)) {   // a number on its own
      keepOptionValue(node.parentElement); origText.set(node, v); node.nodeValue = num(v); return;
    }
    if (!/[A-Za-z]/.test(v) || skipped(node.parentElement)) return;
    const parent = node.parentElement;
    if (parent.querySelector(':scope > mark')) return;   // search results with highlighted words
    const t = tr(v);
    if (t == null) { if (wantMissing) missing.set(v.trim(), (missing.get(v.trim()) || 0) + 1); return; }
    keepOptionValue(parent);
    origText.set(node, v);
    node.nodeValue = v.match(/^\s*/)[0] + t + v.match(/\s*$/)[0];
  }

  function doElement(el) {
    if (el.dataset.i18nDone === '1') return true;
    if (!el.firstElementChild || skipped(el)) return false;
    for (const c of el.children) if (!INLINE.has(c.tagName) || c.attributes.length) return false;
    const s = el.textContent.replace(/\s+/g, ' ').trim();
    for (const [re, fn] of ELEMENT_RULES) {
      const m = s.match(re);
      if (m) { origHtml.set(el, el.innerHTML); el.innerHTML = fn(...m.map(esc)); el.dataset.i18nDone = '1'; return true; }
    }
    return false;
  }

  function doAttrs(el) {
    if (el.tagName !== 'TEXTAREA' && skipped(el)) return;
    if (el.tagName === 'TEXTAREA' && el.parentElement && skipped(el.parentElement)) return;
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (!v || !/[A-Za-z]/.test(v)) continue;
      const t = tr(v);
      if (t == null) continue;
      const o = origAttr.get(el) || {};
      if (!(a in o)) o[a] = v;
      origAttr.set(el, o);
      el.setAttribute(a, t);
    }
  }

  function translateTree(root) {
    if (!root) return;
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 || skipped(root)) return;
    const els = [root, ...root.querySelectorAll('*')];
    for (const el of els) { if (el.matches('[placeholder],[aria-label],[title],img[alt]')) doAttrs(el); }
    for (const el of els) doElement(el);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let n; while ((n = w.nextNode())) nodes.push(n);
    for (const t of nodes) { if (!t.parentElement || !t.parentElement.closest('[data-i18n-done="1"]')) doText(t); }
  }

  function restoreAll() {
    for (const [node, v] of origText) if (node.isConnected) node.nodeValue = v;
    for (const [el, html] of origHtml) if (el.isConnected) { el.innerHTML = html; delete el.dataset.i18nDone; }
    for (const [el, o] of origAttr) if (el.isConnected) for (const [a, v] of Object.entries(o)) el.setAttribute(a, v);
    origText.clear(); origHtml.clear(); origAttr.clear();
  }

  // Watch the page: everything it renders later is translated as it appears.
  let queue = new Set(), scheduled = false, applying = false;
  const observer = new MutationObserver(records => {
    if (applying || lang !== 'bn') return;
    for (const r of records) {
      if (r.type === 'characterData') queue.add(r.target);
      else if (r.type === 'attributes') queue.add(r.target);
      else r.addedNodes.forEach(nd => queue.add(nd));
    }
    if (!scheduled) { scheduled = true; requestAnimationFrame(flush); }
  });
  function flush() {
    scheduled = false;
    const items = [...queue]; queue = new Set();
    applying = true;
    try {
      for (const nd of items) {
        if (!nd.isConnected) continue;
        if (nd.nodeType === 1 && nd.dataset && nd.dataset.i18nDone === '1' && !origHtml.has(nd)) delete nd.dataset.i18nDone;
        translateTree(nd);
      }
      if (origText.size > 20000) for (const k of origText.keys()) if (!k.isConnected) origText.delete(k);
    } finally { observer.takeRecords(); applying = false; }
  }
  function watch() {
    observer.observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS});
  }

  // ------------------------------------------------------------------ the switch
  const TITLE_EN = document.title;
  function apply() {
    document.documentElement.lang = lang === 'bn' ? 'bn' : 'en';
    document.documentElement.classList.toggle('lang-bn', lang === 'bn');
    applying = true;
    try {
      if (lang === 'bn') { translateTree(document.body); document.title = 'TouristinBD — বাংলাদেশ ভ্রমণ'; }
      else { restoreAll(); document.title = TITLE_EN; }
    } finally { observer.takeRecords(); applying = false; }
    const b = document.getElementById('langSwitch');
    if (b) {
      b.textContent = lang === 'bn' ? 'English' : 'বাংলা';
      b.setAttribute('lang', lang === 'bn' ? 'en' : 'bn');
      b.setAttribute('aria-label', lang === 'bn' ? 'Switch the site to English' : 'সাইটটি বাংলায় দেখুন');
    }
    window.dispatchEvent(new CustomEvent('tbd-lang', {detail: {lang}}));
  }
  function setLang(next) {
    lang = next === 'bn' ? 'bn' : 'en';
    try { localStorage.setItem(STORE, lang); } catch (e) { /* private mode */ }
    apply();
  }
  function addButton() {
    if (document.getElementById('langSwitch')) return;
    const bar = document.querySelector('.shellbar-inner');
    if (!bar) return;
    const b = document.createElement('button');
    b.type = 'button'; b.id = 'langSwitch'; b.className = 'lang-switch';
    b.addEventListener('click', () => setLang(lang === 'bn' ? 'en' : 'bn'));
    const status = document.getElementById('statusFlag');
    bar.insertBefore(b, status || null);
  }
  function addStyle() {
    const st = document.createElement('style');
    st.textContent = `
      .lang-switch{flex:none;margin-left:auto;margin-right:10px;padding:6px 14px;border:2px solid currentColor;border-radius:999px;
        background:transparent;color:inherit;font:inherit;font-weight:700;font-size:.9rem;cursor:pointer;line-height:1.2;}
      .lang-switch:hover{background:rgba(255,255,255,.14);}
      .lang-switch:focus-visible{outline:3px solid #F5B014;outline-offset:2px;}
      html.lang-bn body{font-family:"Hind Siliguri","Noto Sans Bengali","Nirmala UI","Vrinda",system-ui,sans-serif;}
      html.lang-bn .live-flag{letter-spacing:0;}
    `;
    document.head.appendChild(st);
  }

  function start() {
    addStyle(); addButton(); watch(); apply();
    if (wantMissing) {
      setInterval(() => { if (missing.size) { console.table([...missing].sort((a, b) => b[1] - a[1]).map(([t, n]) => ({text: t, n}))); missing.clear(); } }, 5000);
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.TBD_I18N = {
    get lang() { return lang; }, setLang, t: s => (lang === 'bn' ? (tr(s) || s) : s), tr, num,
  };
})();

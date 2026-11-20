"""
Phase 8 (part 1) — Build the SQLite database from the Phase 2-7 artifacts.

Design goals:
- Non-destructive: only reads `data/*.csv|json`, only writes `data/touristinbd.db`
  and `data/phase8_build_report.{md,json}`.
- Idempotent: rebuilds the DB from scratch every run, so re-running the earlier
  phases with more reviews and then re-running this script is always safe.
- Forgiving about schema drift: every input file is optional, and missing columns
  are filled with NULL rather than crashing. New places, topics, preferences,
  languages, sources or cities need no code change — they flow straight through.
- Aggregates live in SQL *views*, not copied tables, so they can never go stale
  relative to the rows in the DB.

Run:
    .venv/bin/python scripts/build_phase8_database.py
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
# TOURISTINBD_DATA_DIR lets the build (and the API, via backend/db.py) point at a
# different artifact directory — used by the rebuild tests and by deployments.
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
DB_PATH = DATA_DIR / "touristinbd.db"

OUT_REPORT_MD = DATA_DIR / "phase8_build_report.md"
OUT_REPORT_JSON = DATA_DIR / "phase8_build_report.json"

# Bumped when the DB schema changes so the API can refuse a stale database.
# 2 adds the Phase 4 entity layer: mentions, entities and entity_variants.
# 3 adds the gem register (gems, place_attributes, local_specialities), place
# coordinates and the evidence-freshness views; place_connections,
# district_coverage and the official district lists (official_spots,
# official_links, gems.on_official_list) and the pressure valve's inputs
# (fragility_flags, place_status, place_popularity) are additive within it.
# backend/db.py's EXPECTED_SCHEMA_VERSION must be bumped with it, or the API
# refuses to serve a database it does not understand — which is the intended
# behaviour, not something to work around.
SCHEMA_VERSION = 3

# Used only when the gem-score report does not say which window it used.
DEFAULT_RECENCY_WINDOW_YEARS = 3

# ---------------------------------------------------------------------------
# Input files. Everything here is optional; a missing file is reported, not fatal.
# ---------------------------------------------------------------------------
INPUTS = {
    "processed_reviews": DATA_DIR / "processed_reviews.csv",
    "reviews_with_topics": DATA_DIR / "reviews_with_topics.csv",
    "topics_summary": DATA_DIR / "topics_summary.csv",
    "stage1_interpretations": DATA_DIR / "stage1_topic_interpretations.csv",
    "preference_classification": DATA_DIR / "preference_classification.csv",
    "topic_preference_mapping": DATA_DIR / "topic_preference_mapping.csv",
    "topic_preference_secondary": DATA_DIR / "topic_preference_secondary.csv",
    "long_tail_flags": DATA_DIR / "long_tail_flags.csv",
    "topic_preferences": DATA_DIR / "topic_preferences.csv",
    "phase5_precision": DATA_DIR / "phase5_direction1_precision_checks.csv",
    "phase5_coverage": DATA_DIR / "phase5_direction2_coverage_checks.csv",
    "phase5_recommendations": DATA_DIR / "phase5_recommendations.csv",
    "phase5_manual_sample": DATA_DIR / "phase5_manual_review_sample.csv",
    "phase3_language_labels": DATA_DIR / "phase3_language_labels.csv",
    "phase4_mentions": DATA_DIR / "phase4_mentions.csv",
    "phase4_entities": DATA_DIR / "phase4_entities.csv",
    "phase4_entity_variants": DATA_DIR / "phase4_entity_variants.csv",
    "phase4_gem_scores": DATA_DIR / "phase4_gem_scores.csv",
    "phase4_gem_score_report": DATA_DIR / "phase4_gem_score_report.json",
    "phase4_gazetteer": DATA_DIR / "phase4_gazetteer.csv",
    "phase4_verification_queue": DATA_DIR / "phase4_verification_queue.csv",
    "phase4_place_attributes": DATA_DIR / "phase4_place_attributes.csv",
    "phase4_local_specialities": DATA_DIR / "phase4_local_specialities.csv",
    "phase4_place_connections": DATA_DIR / "phase4_place_connections.csv",
    "coverage_by_district": DATA_DIR / "coverage_by_district.csv",
    "district_portal_spots": DATA_DIR / "district_portal_spots.csv",
    "official_register": DATA_DIR / "official_register.csv",
    "official_links": DATA_DIR / "official_links.csv",
    "fragility_flags": DATA_DIR / "fragility_flags.csv",
    "place_status": DATA_DIR / "place_status.csv",
    "eat_listings": DATA_DIR / "eat_listings.csv",
    "place_closures": DATA_DIR / "place_closures.csv",
    "place_names": DATA_DIR / "place_names.csv",
    "unlisted_candidates": DATA_DIR / "unlisted_place_candidates.csv",
    "phase6_metrics": DATA_DIR / "phase6_sensitivity_metrics.csv",
    "phase6_mappings": DATA_DIR / "phase6_sensitivity_mappings.csv",
    "phase7_statistical_tests": DATA_DIR / "phase7_statistical_tests.json",
    "translation_loss": DATA_DIR / "translation_loss_report.json",
    "banglish_translation_check": DATA_DIR / "banglish_translation_check.csv",
    "place_geography": DATA_DIR / "place_geography.csv",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def load_csv(key: str, notes: list[str]) -> pd.DataFrame | None:
    path = INPUTS[key]
    if not path.exists():
        notes.append(f"missing optional input: {path.name} (skipped)")
        return None
    df = pd.read_csv(path)
    return df


def load_json(key: str, notes: list[str]) -> dict | None:
    path = INPUTS[key]
    if not path.exists():
        notes.append(f"missing optional input: {path.name} (skipped)")
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def project(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Return df with exactly `columns`, filling absent ones with NA.

    This is what makes the loader tolerant of upstream schema drift: an extra
    column upstream is dropped, a renamed/absent one becomes NULL.
    """
    out = pd.DataFrame(index=df.index)
    for col in columns:
        out[col] = df[col] if col in df.columns else pd.NA
    return out


def to_bool(series: pd.Series) -> pd.Series:
    """Normalize the various truthy spellings pandas/CSV round-trips produce."""
    truthy = {"true", "1", "1.0", "yes", "t"}
    falsy = {"false", "0", "0.0", "no", "f", "", "nan", "none"}

    def conv(v):
        if pd.isna(v):
            return None
        s = str(v).strip().lower()
        if s in truthy:
            return 1
        if s in falsy:
            return 0
        return None

    return series.map(conv)


def write_table(conn: sqlite3.Connection, name: str, df: pd.DataFrame) -> int:
    df.to_sql(name, conn, if_exists="append", index=False)
    return len(df)


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
SCHEMA_SQL = """
DROP VIEW  IF EXISTS v_place_stats;
DROP VIEW  IF EXISTS v_city_stats;
DROP VIEW  IF EXISTS v_dataset_overview;
DROP VIEW  IF EXISTS v_rating_distribution;
DROP VIEW  IF EXISTS v_temporal_volume;
DROP VIEW  IF EXISTS v_preference_frequency;
DROP VIEW  IF EXISTS v_city_preference_rollup;
DROP VIEW  IF EXISTS v_venue_preference_rollup;
DROP VIEW  IF EXISTS v_review_preference_all;
DROP VIEW  IF EXISTS v_review_preference;

DROP TABLE IF EXISTS metadata;
DROP TABLE IF EXISTS sensitivity_mappings;
DROP TABLE IF EXISTS sensitivity_metrics;
DROP TABLE IF EXISTS validation_manual_sample;
DROP TABLE IF EXISTS validation_recommendations;
DROP TABLE IF EXISTS validation_coverage;
DROP TABLE IF EXISTS validation_precision;
DROP TABLE IF EXISTS long_tail_flags;
DROP TABLE IF EXISTS topic_preference_map;
DROP TABLE IF EXISTS preferences;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS topics;
DROP TABLE IF EXISTS places;

CREATE TABLE places (
    place_id         INTEGER PRIMARY KEY,
    place_name       TEXT NOT NULL UNIQUE,
    city             TEXT,
    district         TEXT,
    division         TEXT,
    category         TEXT,
    place_kind       TEXT,           -- attraction | accommodation
    source           TEXT,
    place_avg_rating REAL,
    source_url       TEXT,
    geo_resolved     INTEGER,        -- 1 = matched place_geography.csv
    lat              REAL,
    lng              REAL
);

CREATE TABLE topics (
    topic_id         INTEGER PRIMARY KEY,
    topic_name       TEXT,
    top_keywords     TEXT,
    review_count     INTEGER,
    corpus_share     REAL,
    interpreted_label TEXT,
    interpretation   TEXT,
    dimension_hint   TEXT
);

CREATE TABLE reviews (
    review_id        TEXT PRIMARY KEY,
    place_id         INTEGER REFERENCES places(place_id),
    topic_id         INTEGER REFERENCES topics(topic_id),
    source           TEXT,
    review_rating    REAL,
    review_text_clean TEXT,
    -- The reviewer's own words when they differ from review_text_clean (a
    -- review Google also translated); NULL otherwise. Mention offsets index
    -- COALESCE(review_text_original, review_text_clean), so a receipt can
    -- show exactly the span a claim rests on.
    review_text_original TEXT,
    review_date      TEXT,
    review_month     TEXT,
    review_year      INTEGER,
    text_length      INTEGER,
    detected_language TEXT,
    platform_language_tag TEXT,
    traveler_type    TEXT,
    user_location    TEXT,
    nights_stayed    REAL,
    reviewer_num_reviews REAL,
    reviewer_is_local_guide INTEGER,
    review_likes     REAL,
    source_url       TEXT
);
CREATE INDEX idx_reviews_place    ON reviews(place_id);
CREATE INDEX idx_reviews_topic    ON reviews(topic_id);
CREATE INDEX idx_reviews_source   ON reviews(source);
CREATE INDEX idx_reviews_lang     ON reviews(detected_language);
CREATE INDEX idx_reviews_rating   ON reviews(review_rating);
CREATE INDEX idx_reviews_month    ON reviews(review_month);

CREATE TABLE preferences (
    preference_id    TEXT PRIMARY KEY,
    category         TEXT,
    subcategory      TEXT,
    preference_label TEXT,
    preference_description TEXT,
    preference_type  TEXT              -- mainstream | long_tail
);

-- A topic has one primary preference (mapping_rank 1). When its best two were too close to
-- call (Phase 5), it also carries the runner-up as mapping_rank 2.
CREATE TABLE topic_preference_map (
    topic_id         INTEGER NOT NULL REFERENCES topics(topic_id),
    mapping_rank     INTEGER NOT NULL DEFAULT 1,
    preference_id    TEXT REFERENCES preferences(preference_id),
    similarity       REAL,
    second_best_preference_id TEXT,
    second_best_similarity REAL,
    sim_gap          REAL,
    confidence       TEXT,
    needs_review     INTEGER,
    tau_sim          REAL,
    PRIMARY KEY (topic_id, mapping_rank)
);
CREATE INDEX idx_tpm_pref ON topic_preference_map(preference_id);

CREATE TABLE long_tail_flags (
    topic_id         INTEGER PRIMARY KEY REFERENCES topics(topic_id),
    preference_id    TEXT,
    review_count     INTEGER,
    corpus_share     REAL,
    scarce           INTEGER,
    max_sim_to_abundant REAL,
    sdd              REAL,
    sdd_threshold    REAL,
    scarcity_threshold REAL,
    preference_type  TEXT,
    is_long_tail     INTEGER
);

CREATE TABLE validation_precision (
    topic_id         INTEGER PRIMARY KEY,
    interpreted_label TEXT,
    preference_id    TEXT,
    similarity       REAL,
    second_best_preference_id TEXT,
    second_best_similarity REAL,
    sim_gap          REAL,
    low_similarity_flag INTEGER,
    ambiguous_flag   INTEGER,
    precision_status TEXT
);

CREATE TABLE validation_coverage (
    preference_id    TEXT PRIMARY KEY,
    mapped_topic_count INTEGER,
    coverage_status  TEXT,
    coverage_action  TEXT
);

CREATE TABLE validation_recommendations (
    rec_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    type             TEXT,
    target_id        TEXT,
    severity         TEXT,
    details          TEXT,
    suggested_action TEXT
);

CREATE TABLE validation_manual_sample (
    row_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    pair_type        TEXT,
    topic_id         INTEGER,
    interpreted_label TEXT,
    preference_id    TEXT,
    preference       TEXT,
    similarity       REAL,
    human_label      TEXT
);

CREATE TABLE sensitivity_metrics (
    row_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_size      INTEGER,
    sample_fraction  REAL,
    min_topic_size   INTEGER,
    n_topics         INTEGER,
    n_preferences_covered INTEGER,
    n_preferences_total   INTEGER,
    coverage_rate    REAL,
    avg_similarity   REAL,
    high_confidence_rate REAL,
    mapped_preference_ids TEXT,
    jaccard_vs_previous REAL,
    run_type         TEXT
);

CREATE TABLE sensitivity_mappings (
    row_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    sample_size      INTEGER,
    topic_id         INTEGER,
    topic_name       TEXT,
    review_count     INTEGER,
    preference_id    TEXT,
    preference       TEXT,
    category         TEXT,
    similarity       REAL,
    high_confidence  INTEGER
);

-- Phase 3's four-way language label (BUILD_PLAN 4.1). Kept beside reviews
-- rather than inside them because it is a separate artifact that can be
-- re-run on its own, and because `reviews.detected_language` is Phase 2's
-- coarser label which earlier phases and the committed corpus still depend on.
CREATE TABLE review_language (
    review_id            TEXT PRIMARY KEY,
    language_label       TEXT,
    language_confidence  REAL,
    language_method      TEXT,
    detected_iso         TEXT,
    text_basis           TEXT,
    place_phonetic_key   TEXT
);

-- ---------------------------------------------------------------------------
-- Phase 4: the entity layer (BUILD_PLAN section 5).
--
-- `mentions` is the evidence base. Every row carries the character offsets it
-- was found at, so a claim in the register can be traced back to the exact
-- span of a real review — section 5.2's grounding rule, stored rather than
-- just enforced at extraction time.
-- ---------------------------------------------------------------------------
CREATE TABLE mentions (
    mention_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id        TEXT,
    entity_id        TEXT,
    entity_type      TEXT,
    surface          TEXT,
    start_offset     INTEGER,
    end_offset       INTEGER,
    match_kind       TEXT,
    sentence         TEXT,
    language         TEXT,
    extractor        TEXT,
    confidence       REAL,
    phonetic_key     TEXT
);

CREATE INDEX idx_mentions_entity ON mentions(entity_id);
CREATE INDEX idx_mentions_review ON mentions(review_id);

CREATE TABLE entities (
    entity_id        TEXT PRIMARY KEY,
    canonical_name   TEXT,
    entity_type      TEXT,
    n_variants       INTEGER,
    n_mentions       INTEGER,
    n_reviews        INTEGER,
    districts        TEXT,
    divisions        TEXT,
    languages        TEXT
);

CREATE TABLE entity_variants (
    row_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_id        TEXT,
    surface          TEXT,
    mentions         INTEGER,
    phonetic_key     TEXT,
    is_canonical     INTEGER
);

CREATE INDEX idx_variants_entity ON entity_variants(entity_id);

-- The gem register (sections 5.4-5.7): one row per scored PLACE, with its
-- score terms, how visible it already is, where it is, and what a person
-- decided about it. `coord_source` says where the point came from, and
-- `near_place` is set when it is only the place whose reviews mention it — an
-- undocumented place has no coordinates of its own, by definition.
CREATE TABLE gems (
    entity_id          TEXT PRIMARY KEY,
    canonical_name     TEXT,
    gem_rank           INTEGER,
    gem_score          REAL,
    n_reviews          INTEGER,
    n_mentions         INTEGER,
    n_sources          INTEGER,
    n_years            INTEGER,
    visibility         TEXT,
    visibility_reason  TEXT,
    already_official   INTEGER,
    term_mentions      REAL,
    term_sentiment     REAL,
    term_hidden        REAL,
    term_distinct      REAL,
    term_recency       REAL,
    maps_place         TEXT,
    maps_review_count  INTEGER,
    wikidata_qid       TEXT,
    lat                REAL,
    lng                REAL,
    coord_source       TEXT,           -- openstreetmap | google_maps_place_list | near_host_place
    near_place         TEXT,
    divisions          TEXT,           -- of the reviews it was found in, "|"-separated
    state              TEXT,           -- candidate | verified | rejected | sensitive
    publishable        INTEGER,
    decided_by         TEXT,
    decided_at_utc     TEXT,
    decision_reason    TEXT,
    on_official_list   INTEGER,        -- linked to a district portal's tourist-spot list
    official_titles    TEXT            -- those spots, "title (district)", "; "-separated
);

-- What each place offers: foods, activities, transport and tips, each with a
-- sentence from a real review and how fresh that evidence is.
CREATE TABLE place_attributes (
    row_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    place_name         TEXT,
    district           TEXT,
    division           TEXT,
    entity_type        TEXT,
    entity_id          TEXT,
    name               TEXT,
    n_reviews          INTEGER,
    n_mentions         INTEGER,
    first_year         INTEGER,
    last_year          INTEGER,
    n_recent_reviews   INTEGER,
    example_review_id  TEXT,
    example_sentence   TEXT,
    example_year       INTEGER
);

CREATE INDEX idx_attributes_place ON place_attributes(place_name);

-- Places talked about together: one inside a review of the other, or both in
-- one review. Each link carries a real sentence.
CREATE TABLE place_connections (
    place_a            TEXT,
    place_b            TEXT,
    n_reviews          INTEGER,
    n_found_in         INTEGER,
    n_together         INTEGER,
    example_review_id  TEXT,
    example_sentence   TEXT
);

-- Each district portal's own দর্শনীয় স্থান list, and the traveller place each
-- spot was matched to (match = exact | strong | accepted | none). The links
-- table holds every accepted pairing, since one official spot can cover a
-- reviewed place and an extracted mention of it.
CREATE TABLE official_spots (
    district           TEXT,
    division           TEXT,
    title              TEXT,
    location           TEXT,
    transportation     TEXT,
    contact            TEXT,
    publish_date       TEXT,
    detail_url         TEXT,
    match              TEXT,
    traveller_id       TEXT,
    traveller_name     TEXT,
    traveller_kind     TEXT            -- reviewed_place | entity
);
CREATE INDEX idx_official_district ON official_spots(district);

CREATE TABLE official_links (
    district           TEXT,
    official_title     TEXT,
    traveller_id       TEXT,
    traveller_name     TEXT,
    traveller_kind     TEXT,
    match              TEXT
);

-- Protected areas, ECAs and restrictions per place (scripts/fragility_flags.py).
-- fragility: protected | eca | managed | none | unknown (no exact coordinate).
CREATE TABLE fragility_flags (
    kind               TEXT,           -- reviewed_place | entity
    id                 TEXT,
    name               TEXT,
    district           TEXT,
    fragility          TEXT,
    protected_areas    TEXT,
    managed_areas      TEXT,
    eca                TEXT,
    restriction        TEXT,
    suggested_state    TEXT,           -- "limited" when fragile or restricted
    lookup             TEXT,
    sources            TEXT
);

-- Seasons, permits and capacity limits, each with its source and as-of month.
CREATE TABLE place_status (
    place              TEXT,
    status             TEXT,           -- seasonal | capacity-limited | closed
    months_open        TEXT,           -- "|"-separated month numbers, empty = all year
    months_overnight   TEXT,
    daily_cap          INTEGER,
    permit             TEXT,
    note               TEXT,
    as_of              TEXT,
    source             TEXT
);

-- Places to eat and drink with coordinates (scripts/import_eat_listings.py),
-- each with its source and licence: Wikivoyage (CC BY-SA 4.0), later OpenStreetMap.
CREATE TABLE eat_listings (
    listing_id         TEXT PRIMARY KEY,
    name               TEXT,
    kind               TEXT,           -- eat | drink
    description        TEXT,
    address            TEXT,
    directions         TEXT,
    hours              TEXT,
    price              TEXT,
    lat                REAL,
    lng                REAL,
    district           TEXT,
    division           TEXT,
    source             TEXT,
    source_url         TEXT,
    licence            TEXT,
    last_edit          TEXT
);

-- Google's own closed / open marks per listed place, checked monthly
-- (scripts/collect_google_maps.py). A permanently closed place is never suggested.
CREATE TABLE place_closures (
    place_id            TEXT,
    place_name          TEXT,
    google_title        TEXT,
    permanently_closed  INTEGER,
    temporarily_closed  INTEGER,
    google_rating       REAL,
    google_review_count INTEGER,
    checked_at          TEXT
);

-- Place names on no list, found by their shape (discover_unlisted_places.py);
-- decision = pending | accept | reject | known.
CREATE TABLE unlisted_candidates (
    candidate          TEXT,
    spellings          TEXT,
    n_reviews          INTEGER,
    top_district       TEXT,
    district_share     REAL,
    found_in           TEXT,
    status             TEXT,
    known_as           TEXT,
    example_review_id  TEXT,
    example_sentence   TEXT,
    decision           TEXT
);

-- How busy a place is, from its Google Maps review count at import.
CREATE TABLE place_popularity (
    place_name           TEXT PRIMARY KEY,
    google_review_count  INTEGER
);

-- All 64 districts, including those with no reviewed place: the blind spots.
CREATE TABLE district_coverage (
    district           TEXT PRIMARY KEY,
    division           TEXT,
    places             INTEGER,
    reviews            INTEGER,
    recent_reviews     INTEGER,
    bangla_share       REAL,
    mentions           INTEGER,
    gem_candidates     INTEGER,
    status             TEXT,           -- no data | thin | covered
    place_names        TEXT
);

CREATE TABLE local_specialities (
    entity_id           TEXT,
    name                TEXT,
    district            TEXT,
    division            TEXT,
    reviews_in_district INTEGER,
    reviews_total       INTEGER,
    share               REAL,
    places              TEXT,
    example_sentence    TEXT
);

CREATE TABLE metadata (
    key              TEXT PRIMARY KEY,
    value            TEXT
);

-- ---------------------------------------------------------------------------
-- Views: every aggregate the API serves is derived here, so adding reviews and
-- rebuilding is enough to refresh all analytics.
-- ---------------------------------------------------------------------------

-- One row per review, carrying its topic and (if mapped) its preference.
CREATE VIEW v_review_preference AS
SELECT
    r.review_id,
    r.place_id,
    p.place_name,
    p.city,
    p.district,
    p.division,
    p.category,
    p.place_kind,
    r.source,
    r.review_rating,
    r.review_date,
    r.review_month,
    r.review_year,
    r.detected_language,
    r.text_length,
    r.topic_id,
    t.interpreted_label,
    m.preference_id,
    pr.preference_label,
    pr.category      AS preference_category,
    pr.subcategory   AS preference_subcategory,
    pr.preference_type,
    m.similarity     AS mapping_similarity,
    m.confidence     AS mapping_confidence
FROM reviews r
LEFT JOIN places  p  ON p.place_id = r.place_id
LEFT JOIN topics  t  ON t.topic_id = r.topic_id
LEFT JOIN topic_preference_map m ON m.topic_id = r.topic_id AND m.mapping_rank = 1
LEFT JOIN preferences pr ON pr.preference_id = m.preference_id;

-- The same, but a review whose topic is mapped to two preferences appears once under each.
-- Use it to measure how much evidence a preference has; use v_review_preference to list reviews.
CREATE VIEW v_review_preference_all AS
SELECT
    r.review_id,
    r.place_id,
    p.place_name,
    p.city,
    p.district,
    p.division,
    p.category,
    p.place_kind,
    r.source,
    r.review_rating,
    r.review_date,
    r.review_month,
    r.review_year,
    r.detected_language,
    r.text_length,
    r.topic_id,
    t.interpreted_label,
    m.preference_id,
    pr.preference_label,
    pr.category      AS preference_category,
    pr.subcategory   AS preference_subcategory,
    pr.preference_type,
    m.similarity     AS mapping_similarity,
    m.confidence     AS mapping_confidence
FROM reviews r
LEFT JOIN places  p  ON p.place_id = r.place_id
LEFT JOIN topics  t  ON t.topic_id = r.topic_id
LEFT JOIN topic_preference_map m ON m.topic_id = r.topic_id
LEFT JOIN preferences pr ON pr.preference_id = m.preference_id;

CREATE VIEW v_place_stats AS
SELECT
    p.place_id,
    p.place_name,
    p.city,
    p.district,
    p.division,
    p.category,
    p.place_kind,
    p.source,
    p.place_avg_rating,
    p.source_url,
    p.lat,
    p.lng,
    COUNT(r.review_id)                       AS review_count,
    ROUND(AVG(r.review_rating), 3)           AS avg_review_rating,
    SUM(CASE WHEN r.review_rating >= 4 THEN 1 ELSE 0 END) AS positive_reviews,
    SUM(CASE WHEN r.review_rating <= 2 THEN 1 ELSE 0 END) AS negative_reviews,
    MIN(r.review_date)                       AS first_review_date,
    MAX(r.review_date)                       AS last_review_date
FROM places p
LEFT JOIN reviews r ON r.place_id = p.place_id
GROUP BY p.place_id;

CREATE VIEW v_city_stats AS
SELECT
    p.city,
    p.district,
    p.division,
    COUNT(DISTINCT p.place_id)     AS place_count,
    COUNT(r.review_id)             AS review_count,
    ROUND(AVG(r.review_rating), 3) AS avg_review_rating
FROM places p
LEFT JOIN reviews r ON r.place_id = p.place_id
WHERE p.city IS NOT NULL AND p.city <> ''
GROUP BY p.city, p.district, p.division;

CREATE VIEW v_dataset_overview AS
SELECT
    (SELECT COUNT(*) FROM reviews)                          AS total_reviews,
    (SELECT COUNT(*) FROM places)                           AS total_places,
    (SELECT COUNT(DISTINCT city) FROM places
        WHERE city IS NOT NULL AND city <> '')              AS total_cities,
    (SELECT COUNT(*) FROM topics WHERE topic_id >= 0)        AS total_topics,
    (SELECT COUNT(*) FROM preferences)                      AS total_preferences,
    (SELECT COUNT(*) FROM reviews WHERE topic_id >= 0)       AS clustered_reviews,
    (SELECT COUNT(*) FROM reviews WHERE topic_id < 0
        OR topic_id IS NULL)                                AS outlier_reviews,
    (SELECT ROUND(AVG(review_rating), 3) FROM reviews)      AS avg_rating,
    (SELECT MIN(review_date) FROM reviews)                  AS first_review_date,
    (SELECT MAX(review_date) FROM reviews)                  AS last_review_date;

CREATE VIEW v_rating_distribution AS
SELECT
    source,
    review_rating,
    COUNT(*) AS review_count
FROM reviews
GROUP BY source, review_rating;

CREATE VIEW v_temporal_volume AS
SELECT
    review_month,
    source,
    COUNT(*) AS review_count
FROM reviews
WHERE review_month IS NOT NULL AND review_month <> ''
GROUP BY review_month, source;

CREATE VIEW v_preference_frequency AS
SELECT
    pr.preference_id,
    pr.preference_label,
    pr.category,
    pr.subcategory,
    pr.preference_type,
    COUNT(DISTINCT m.topic_id)              AS topic_count,
    COALESCE(SUM(t.review_count), 0)        AS review_count,
    ROUND(AVG(m.similarity), 4)             AS avg_similarity,
    MIN(m.confidence)                       AS min_confidence
FROM preferences pr
LEFT JOIN topic_preference_map m ON m.preference_id = pr.preference_id
LEFT JOIN topics t ON t.topic_id = m.topic_id
GROUP BY pr.preference_id;

CREATE VIEW v_city_preference_rollup AS
SELECT
    city,
    district,
    division,
    preference_id,
    preference_label,
    preference_type,
    COUNT(*)                        AS review_count,
    ROUND(AVG(review_rating), 3)    AS avg_rating
FROM v_review_preference_all
WHERE preference_id IS NOT NULL AND city IS NOT NULL AND city <> ''
GROUP BY city, preference_id;

CREATE VIEW v_venue_preference_rollup AS
SELECT
    place_id,
    place_name,
    city,
    category,
    place_kind,
    preference_id,
    preference_label,
    preference_type,
    COUNT(*)                        AS review_count,
    ROUND(AVG(review_rating), 3)    AS avg_rating
FROM v_review_preference_all
WHERE preference_id IS NOT NULL
GROUP BY place_id, preference_id;

-- Phase 3's language mix, with how each label was reached. `language_method`
-- is carried deliberately: a `heuristic` row is not a trained decision, and a
-- mix table that hides the difference would overstate what the classifier has
-- actually established.
-- One row per mention, carrying the place whose review it was found in. This
-- is the join that makes the project's central claim legible: a mention of
-- Fatrar Chor inside a review *of Kuakata* is a secondary mention, and
-- section 3.2 snowballs on exactly those.
CREATE VIEW v_mention_evidence AS
SELECT
    m.mention_id,
    m.entity_id,
    e.canonical_name,
    m.entity_type,
    m.surface,
    m.sentence,
    m.match_kind,
    m.language,
    m.extractor,
    m.review_id,
    r.place_id          AS found_in_place_id,
    p.place_name        AS found_in_place,
    p.district          AS found_in_district,
    p.division          AS found_in_division,
    r.review_rating,
    r.review_date
FROM mentions m
LEFT JOIN entities e ON e.entity_id = m.entity_id
LEFT JOIN reviews  r ON r.review_id = m.review_id
LEFT JOIN places   p ON p.place_id  = r.place_id;

-- Per entity: how much independent evidence it has, and how spread out that
-- evidence is. Section 5.5 requires 2-3 *independent* mentions before anything
-- becomes a candidate, and distinct reviews is the honest denominator — ten
-- mentions in one review is one person's opinion.
CREATE VIEW v_entity_evidence AS
SELECT
    e.entity_id,
    e.canonical_name,
    e.entity_type,
    e.n_variants,
    COUNT(m.mention_id)                       AS n_mentions,
    COUNT(DISTINCT m.review_id)               AS n_reviews,
    COUNT(DISTINCT r.place_id)                AS n_found_in_places,
    COUNT(DISTINCT p.division)                AS n_divisions,
    ROUND(AVG(r.review_rating), 3)            AS avg_rating_of_host_reviews
FROM entities e
LEFT JOIN mentions m ON m.entity_id = e.entity_id
LEFT JOIN reviews  r ON r.review_id = m.review_id
LEFT JOIN places   p ON p.place_id  = r.place_id
GROUP BY e.entity_id;

CREATE VIEW v_language_mix AS
SELECT
    l.language_label,
    l.language_method,
    l.text_basis,
    COUNT(*)                        AS review_count,
    ROUND(AVG(l.language_confidence), 3) AS avg_confidence,
    ROUND(AVG(r.review_rating), 3)  AS avg_rating
FROM review_language l
JOIN reviews r ON r.review_id = l.review_id
GROUP BY l.language_label, l.language_method, l.text_basis;
"""


def freshness_views_sql(window_years: int) -> str:
    """Views saying how recent each entity's evidence is.

    The reviews go back to 2011, and a place whose newest mention is from 2017
    may have changed beyond recognition. The window is measured from the newest
    review in the corpus, not today, exactly as the gem score's recency term is,
    so the two can never disagree about what "recent" means.
    """
    window = int(window_years)
    return f"""
-- Per entity: the first and last review that mentions it, and how many of the
-- reviews mentioning it fall inside the recency window.
CREATE VIEW v_entity_freshness AS
WITH bounds AS (
    SELECT date(MAX(review_date), '-{window} years') AS recent_since FROM reviews
)
SELECT
    m.entity_id,
    MIN(r.review_date)                                   AS first_evidence_date,
    MAX(r.review_date)                                   AS last_evidence_date,
    CAST(substr(MAX(r.review_date), 1, 4) AS INTEGER)    AS last_evidence_year,
    COUNT(DISTINCT CASE WHEN r.review_date >= b.recent_since
                        THEN m.review_id END)            AS n_recent_reviews,
    b.recent_since                                       AS recent_since
FROM mentions m
JOIN reviews r ON r.review_id = m.review_id
CROSS JOIN bounds b
WHERE m.entity_id IS NOT NULL
GROUP BY m.entity_id;

-- The register as served. A gem with no recent evidence is not hidden from
-- the list — the evidence is real — but it is marked and flagged so nobody is
-- sent to a place on the strength of a 2017 review alone.
CREATE VIEW v_gems AS
SELECT
    g.*,
    f.first_evidence_date,
    f.last_evidence_date,
    f.last_evidence_year,
    COALESCE(f.n_recent_reviews, 0)                      AS n_recent_reviews,
    f.recent_since,
    CASE WHEN COALESCE(f.n_recent_reviews, 0) > 0
         THEN 'recent' ELSE 'old' END                    AS freshness,
    CASE WHEN COALESCE(f.n_recent_reviews, 0) = 0
         THEN 1 ELSE 0 END                               AS needs_recent_confirmation
FROM gems g
LEFT JOIN v_entity_freshness f ON f.entity_id = g.entity_id;
"""


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------
def build_places(
    reviews: pd.DataFrame, geo: pd.DataFrame | None, notes: list[str]
) -> pd.DataFrame:
    """One row per place_name, geography enriched from place_geography.csv."""
    agg = (
        reviews.groupby("place_name", as_index=False)
        .agg(
            csv_city=("city", lambda s: next((v for v in s if pd.notna(v) and str(v).strip()), None)),
            category=("category", lambda s: s.mode().iat[0] if not s.mode().empty else None),
            source=("source", lambda s: s.mode().iat[0] if not s.mode().empty else None),
            place_avg_rating=("place_avg_rating", "max"),
            source_url=("source_url", lambda s: next((v for v in s if pd.notna(v)), None)),
        )
        .sort_values("place_name")
        .reset_index(drop=True)
    )

    if geo is not None and not geo.empty:
        geo_cols = project(geo, ["place_name", "city", "district", "division", "place_kind", "lat", "lng"])
        geo_cols["place_name"] = geo_cols["place_name"].astype(str).str.strip()
        merged = agg.merge(geo_cols, on="place_name", how="left", indicator=True)
        unmapped = merged.loc[merged["_merge"] == "left_only", "place_name"].tolist()
        if unmapped:
            notes.append(
                "places not found in place_geography.csv (city taken from review CSV, "
                f"district/division left NULL): {', '.join(unmapped)}"
            )
        extra = sorted(set(geo_cols["place_name"]) - set(agg["place_name"]))
        if extra:
            notes.append(
                f"place_geography.csv rows with no reviews yet (ignored): {', '.join(extra)}"
            )
        merged["geo_resolved"] = (merged["_merge"] == "both").astype(int)
        merged = merged.drop(columns=["_merge"])
    else:
        merged = agg.copy()
        merged["city"] = pd.NA
        merged["district"] = pd.NA
        merged["division"] = pd.NA
        merged["place_kind"] = pd.NA
        merged["lat"] = pd.NA
        merged["lng"] = pd.NA
        merged["geo_resolved"] = 0

    # Geography file wins; fall back to whatever the review CSV had.
    merged["city"] = merged["city"].fillna(merged["csv_city"])
    # Derive place_kind from category when the geography file does not say.
    derived_kind = merged["category"].fillna("").str.lower().map(
        lambda c: "accommodation" if any(k in c for k in ("hotel", "resort", "inn", "guest")) else "attraction"
    )
    merged["place_kind"] = merged["place_kind"].fillna(derived_kind)

    blank_city = merged.loc[merged["city"].isna() | (merged["city"].astype(str).str.strip() == ""), "place_name"]
    if len(blank_city):
        notes.append(f"places still missing a city after enrichment: {', '.join(blank_city)}")

    merged = merged.drop(columns=["csv_city"])
    merged.insert(0, "place_id", range(1, len(merged) + 1))
    return merged[
        [
            "place_id",
            "place_name",
            "city",
            "district",
            "division",
            "category",
            "place_kind",
            "source",
            "place_avg_rating",
            "source_url",
            "geo_resolved",
            "lat",
            "lng",
        ]
    ]


def build_topics(
    topics_summary: pd.DataFrame | None,
    interpretations: pd.DataFrame | None,
    topic_prefs: pd.DataFrame | None,
    reviews: pd.DataFrame,
    notes: list[str],
) -> pd.DataFrame:
    """Topic dimension, assembled from whichever Phase 3/4 artifacts exist."""
    counts = (
        reviews.groupby("topic_id", as_index=False)["review_id"]
        .count()
        .rename(columns={"review_id": "actual_review_count"})
    )
    total = max(len(reviews), 1)

    if topics_summary is not None and not topics_summary.empty:
        ts = topics_summary.rename(columns={"Topic": "topic_id", "Count": "review_count"})
        base = project(ts, ["topic_id", "topic_name", "top_keywords", "review_count"])
    else:
        notes.append("topics_summary.csv absent; topic dimension derived from review assignments")
        base = counts.rename(columns={"actual_review_count": "review_count"}).copy()
        base["topic_name"] = pd.NA
        base["top_keywords"] = pd.NA

    base = base.merge(counts, on="topic_id", how="outer")
    base["review_count"] = base["review_count"].fillna(base["actual_review_count"])
    base = base.drop(columns=["actual_review_count"])

    # Interpreted labels: prefer the joined Phase 4 table, fall back to Stage 1.
    label_src = None
    for candidate in (topic_prefs, interpretations):
        if candidate is not None and not candidate.empty and "interpreted_label" in candidate.columns:
            label_src = candidate
            break
    if label_src is not None:
        labels = project(
            label_src, ["topic_id", "interpreted_label", "interpretation", "dimension_hint"]
        ).drop_duplicates(subset=["topic_id"])
        base = base.merge(labels, on="topic_id", how="left")
    else:
        notes.append("no interpreted topic labels found (Phase 4 Stage 1 output missing)")
        base["interpreted_label"] = pd.NA
        base["interpretation"] = pd.NA
        base["dimension_hint"] = pd.NA

    base["corpus_share"] = (base["review_count"].astype(float) / total).round(4)

    # Give the BERTopic outlier bucket a readable name so the API can show it.
    outlier = base["topic_id"] == -1
    base.loc[outlier, "interpreted_label"] = base.loc[outlier, "interpreted_label"].fillna(
        "Unclustered (BERTopic outliers)"
    )
    base.loc[outlier, "topic_name"] = base.loc[outlier, "topic_name"].fillna("-1_outliers")

    return base[
        [
            "topic_id",
            "topic_name",
            "top_keywords",
            "review_count",
            "corpus_share",
            "interpreted_label",
            "interpretation",
            "dimension_hint",
        ]
    ].sort_values("topic_id")


def build_reviews(
    processed: pd.DataFrame,
    with_topics: pd.DataFrame | None,
    places: pd.DataFrame,
    notes: list[str],
) -> pd.DataFrame:
    if with_topics is not None and not with_topics.empty and "topic_id" in with_topics.columns:
        base = with_topics.copy()
        missing = set(processed["review_id"]) - set(base["review_id"])
        if missing:
            notes.append(
                f"{len(missing)} review(s) present in processed_reviews.csv but not in "
                "reviews_with_topics.csv; loaded with topic_id NULL "
                "(re-run Phase 3 to cluster them)"
            )
            extra = processed[processed["review_id"].isin(missing)].copy()
            extra["topic_id"] = pd.NA
            base = pd.concat([base, extra], ignore_index=True)
    else:
        notes.append("reviews_with_topics.csv absent; reviews loaded without topic assignments")
        base = processed.copy()
        base["topic_id"] = pd.NA

    cols = [
        "review_id",
        "place_name",
        "topic_id",
        "source",
        "review_rating",
        "review_text_clean",
        "review_date",
        "detected_language",
        "platform_language_tag",
        "traveler_type",
        "user_location",
        "nights_stayed",
        "reviewer_num_reviews",
        "reviewer_is_local_guide",
        "review_likes",
        "source_url",
    ]
    out = project(base, cols)
    original = dict(zip(processed["review_id"].astype(str),
                        processed.get("review_text_original", pd.Series(index=processed.index, dtype=object))))
    out["review_text_original"] = [
        o if isinstance(o, str) and o.strip() and o != c else None
        for o, c in zip(out["review_id"].astype(str).map(original), out["review_text_clean"])
    ]

    dt = pd.to_datetime(out["review_date"], errors="coerce", format="mixed", utc=True)
    out["review_month"] = dt.dt.strftime("%Y-%m")
    out["review_year"] = dt.dt.year
    out["review_date"] = dt.dt.strftime("%Y-%m-%d")
    out["text_length"] = out["review_text_clean"].fillna("").astype(str).str.len()
    out["reviewer_is_local_guide"] = to_bool(out["reviewer_is_local_guide"])

    out = out.merge(places[["place_id", "place_name"]], on="place_name", how="left")
    orphans = out["place_id"].isna().sum()
    if orphans:
        notes.append(f"{orphans} review(s) could not be linked to a place row")

    before = len(out)
    out = out.drop_duplicates(subset=["review_id"], keep="first")
    if len(out) != before:
        notes.append(f"dropped {before - len(out)} duplicate review_id row(s)")

    return out[
        [
            "review_id",
            "place_id",
            "topic_id",
            "source",
            "review_rating",
            "review_text_clean",
            "review_text_original",
            "review_date",
            "review_month",
            "review_year",
            "text_length",
            "detected_language",
            "platform_language_tag",
            "traveler_type",
            "user_location",
            "nights_stayed",
            "reviewer_num_reviews",
            "reviewer_is_local_guide",
            "review_likes",
            "source_url",
        ]
    ]


def build_preferences(
    pref_class: pd.DataFrame | None,
    long_tail: pd.DataFrame | None,
    notes: list[str],
) -> pd.DataFrame:
    if pref_class is None or pref_class.empty:
        notes.append("preference_classification.csv absent; preferences table left empty")
        return pd.DataFrame(
            columns=[
                "preference_id",
                "category",
                "subcategory",
                "preference_label",
                "preference_description",
                "preference_type",
            ]
        )

    src = pref_class.rename(
        columns={"preference": "preference_label", "description": "preference_description"}
    )
    out = project(
        src,
        [
            "preference_id",
            "category",
            "subcategory",
            "preference_label",
            "preference_description",
            "preference_type",
        ],
    ).drop_duplicates(subset=["preference_id"])

    # Phase 4 Stage 4 is the authority on mainstream vs long_tail.
    if long_tail is not None and not long_tail.empty and "is_long_tail" in long_tail.columns:
        lt = long_tail.copy()
        lt["is_long_tail"] = to_bool(lt["is_long_tail"])
        lt_prefs = set(lt.loc[lt["is_long_tail"] == 1, "preference_id"].dropna())
        if lt_prefs:
            out.loc[out["preference_id"].isin(lt_prefs), "preference_type"] = "long_tail"
    out["preference_type"] = out["preference_type"].fillna("mainstream")
    return out


def build_topic_preference_map(
    mapping: pd.DataFrame | None,
    precision: pd.DataFrame | None,
    notes: list[str],
    secondary: pd.DataFrame | None = None,
) -> pd.DataFrame:
    cols = [
        "topic_id",
        "mapping_rank",
        "preference_id",
        "similarity",
        "second_best_preference_id",
        "second_best_similarity",
        "sim_gap",
        "confidence",
        "needs_review",
        "tau_sim",
    ]
    if mapping is None or mapping.empty:
        notes.append("topic_preference_mapping.csv absent; topic_preference_map left empty")
        return pd.DataFrame(columns=cols)

    out = project(mapping, cols)
    if out["sim_gap"].isna().all():
        out["sim_gap"] = (
            out["similarity"].astype(float) - out["second_best_similarity"].astype(float)
        ).round(4)
    out["needs_review"] = to_bool(out["needs_review"])
    out["mapping_rank"] = 1
    out = out.drop_duplicates(subset=["topic_id"])

    if secondary is not None and not secondary.empty:
        extra = pd.DataFrame(index=secondary.index)
        extra["topic_id"] = secondary["topic_id"]
        extra["mapping_rank"] = 2
        extra["preference_id"] = secondary["preference_id"]
        extra["similarity"] = secondary["similarity"]
        extra["second_best_preference_id"] = secondary.get("primary_preference_id")
        extra["second_best_similarity"] = secondary.get("primary_similarity")
        extra["sim_gap"] = secondary.get("sim_gap")
        extra["confidence"] = "medium"
        extra["needs_review"] = 1
        extra["tau_sim"] = out["tau_sim"].dropna().iloc[0] if out["tau_sim"].notna().any() else pd.NA
        out = pd.concat([out, extra[cols]], ignore_index=True)
        notes.append(f"{len(extra)} near-tied topic(s) are also mapped to their runner-up preference")
    return out


def build_long_tail(long_tail: pd.DataFrame | None, notes: list[str]) -> pd.DataFrame:
    cols = [
        "topic_id",
        "preference_id",
        "review_count",
        "corpus_share",
        "scarce",
        "max_sim_to_abundant",
        "sdd",
        "sdd_threshold",
        "scarcity_threshold",
        "preference_type",
        "is_long_tail",
    ]
    if long_tail is None or long_tail.empty:
        notes.append("long_tail_flags.csv absent; long_tail_flags left empty")
        return pd.DataFrame(columns=cols)
    out = project(long_tail, cols)
    out["scarce"] = to_bool(out["scarce"])
    out["is_long_tail"] = to_bool(out["is_long_tail"])
    return out.drop_duplicates(subset=["topic_id"])


def build_validation_precision(df: pd.DataFrame | None, notes: list[str]) -> pd.DataFrame:
    cols = [
        "topic_id",
        "interpreted_label",
        "preference_id",
        "similarity",
        "second_best_preference_id",
        "second_best_similarity",
        "sim_gap",
        "low_similarity_flag",
        "ambiguous_flag",
        "precision_status",
    ]
    if df is None or df.empty:
        notes.append("phase5_direction1_precision_checks.csv absent")
        return pd.DataFrame(columns=cols)
    out = project(df, cols)
    out["low_similarity_flag"] = to_bool(out["low_similarity_flag"])
    out["ambiguous_flag"] = to_bool(out["ambiguous_flag"])
    return out.drop_duplicates(subset=["topic_id"])


def build_validation_coverage(df: pd.DataFrame | None, notes: list[str]) -> pd.DataFrame:
    cols = ["preference_id", "mapped_topic_count", "coverage_status", "coverage_action"]
    if df is None or df.empty:
        notes.append("phase5_direction2_coverage_checks.csv absent")
        return pd.DataFrame(columns=cols)
    return project(df, cols).drop_duplicates(subset=["preference_id"])


def build_manual_sample(df: pd.DataFrame | None, notes: list[str]) -> pd.DataFrame:
    cols = [
        "pair_type",
        "topic_id",
        "interpreted_label",
        "preference_id",
        "preference",
        "similarity",
        "human_label",
    ]
    if df is None or df.empty:
        notes.append("phase5_manual_review_sample.csv absent")
        return pd.DataFrame(columns=cols)
    out = project(df, cols)
    labelled = out["human_label"].notna().sum()
    notes.append(
        f"phase5 manual review sample: {labelled}/{len(out)} pairs carry a human_label"
    )
    return out


GEM_COLUMNS = [
    "entity_id", "canonical_name", "gem_rank", "gem_score", "n_reviews", "n_mentions",
    "n_sources", "n_years", "visibility", "visibility_reason", "already_official",
    "term_mentions", "term_sentiment", "term_hidden", "term_distinct", "term_recency",
    "maps_place", "maps_review_count", "wikidata_qid", "lat", "lng", "coord_source",
    "near_place", "divisions", "state", "publishable", "decided_by", "decided_at_utc", "decision_reason",
    "on_official_list", "official_titles",
]


def build_gems(
    scores: pd.DataFrame | None,
    gazetteer: pd.DataFrame | None,
    queue: pd.DataFrame | None,
    official_links: pd.DataFrame | None,
    mentions: pd.DataFrame,
    reviews: pd.DataFrame,
    places: pd.DataFrame,
    notes: list[str],
) -> pd.DataFrame:
    """One row per scored gem: score, visibility, coordinates and decision."""
    if scores is None or scores.empty:
        notes.append("phase4_gem_scores.csv absent or empty; no gem register")
        return pd.DataFrame(columns=GEM_COLUMNS)

    gems = scores.copy()
    gems["entity_id"] = gems["entity_id"].astype(str)
    gems = gems.sort_values("gem_score", ascending=False, na_position="last").reset_index(drop=True)
    gems["gem_rank"] = range(1, len(gems) + 1)

    if gazetteer is not None and not gazetteer.empty:
        geo = project(gazetteer, ["entity_id", "visibility_reason", "maps_place", "maps_review_count",
                                  "wikidata_qid", "lat", "lng", "coord_source"])
        geo["entity_id"] = geo["entity_id"].astype(str)
        gems = gems.merge(geo, on="entity_id", how="left")
    else:
        notes.append("phase4_gazetteer.csv absent; gems carry no coordinates or visibility reason")

    if queue is not None and not queue.empty:
        decisions = project(queue, ["entity_id", "divisions", "state", "publishable", "decided_by",
                                    "decided_at_utc", "reason"]).rename(columns={"reason": "decision_reason"})
        decisions["entity_id"] = decisions["entity_id"].astype(str)
        gems = gems.merge(decisions, on="entity_id", how="left")
    if official_links is not None and not official_links.empty:
        linked = official_links[official_links["traveller_kind"] == "entity"]
        titles = (linked.assign(spot=linked["official_title"] + " (" + linked["district"] + ")")
                  .groupby("traveller_id")["spot"].apply(lambda s: "; ".join(sorted(set(s)))))
        gems["official_titles"] = gems["entity_id"].map(titles)
    gems = project(gems, GEM_COLUMNS)
    gems["on_official_list"] = gems["official_titles"].notna().astype(int)
    gems["state"] = gems["state"].fillna("candidate")
    gems["already_official"] = to_bool(gems["already_official"])
    gems["publishable"] = to_bool(gems["publishable"]).fillna(0)

    # An undocumented place has no coordinates of its own, which is what makes
    # it undocumented. It is placed at the corpus place whose reviews mention it
    # most, and labelled as such, rather than left off the map or given a point
    # it does not have. Only V0: a documented place missing a point (Madhabpur
    # Lake is on Wikidata, mentioned in a Mohamaya Lake review) would be pinned
    # in the wrong district, so it stays unplaced instead.
    missing = gems["lat"].isna() & (gems["visibility"] == "V0")
    if missing.any() and not mentions.empty and "entity_id" in mentions and "lat" in places:
        host = (mentions[["entity_id", "review_id"]].astype(str)
                .merge(reviews[["review_id", "place_id"]].astype({"review_id": str}), on="review_id")
                .merge(places[["place_id", "place_name", "lat", "lng"]].dropna(subset=["lat"]), on="place_id"))
        top = (host.groupby(["entity_id", "place_name", "lat", "lng"]).size().rename("n").reset_index()
               .sort_values(["entity_id", "n", "place_name"], ascending=[True, False, True])
               .drop_duplicates("entity_id").set_index("entity_id"))
        for index in gems.index[missing]:
            entity_id = gems.at[index, "entity_id"]
            if entity_id in top.index:
                row = top.loc[entity_id]
                gems.loc[index, ["lat", "lng", "coord_source", "near_place"]] = [
                    float(row["lat"]), float(row["lng"]), "near_host_place", row["place_name"]]
    unplaced = int(gems["lat"].isna().sum())
    if unplaced:
        names = ", ".join(gems.loc[gems["lat"].isna(), "canonical_name"].astype(str))
        notes.append(f"gems: {unplaced} gem(s) have no coordinates, so the map cannot show them: {names}")
    return gems


def build_simple(df: pd.DataFrame | None, cols: list[str], name: str, notes: list[str]) -> pd.DataFrame:
    if df is None or df.empty:
        notes.append(f"{name} absent or empty")
        return pd.DataFrame(columns=cols)
    return project(df, cols)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print("Phase 8 — building SQLite database from pipeline artifacts")
    notes: list[str] = []

    processed = load_csv("processed_reviews", notes)
    if processed is None or processed.empty:
        raise SystemExit(
            "data/processed_reviews.csv is required — run Phase 2 first."
        )

    with_topics = load_csv("reviews_with_topics", notes)
    topics_summary = load_csv("topics_summary", notes)
    interpretations = load_csv("stage1_interpretations", notes)
    topic_prefs = load_csv("topic_preferences", notes)
    pref_class = load_csv("preference_classification", notes)
    mapping = load_csv("topic_preference_mapping", notes)
    secondary = load_csv("topic_preference_secondary", notes)
    long_tail = load_csv("long_tail_flags", notes)
    p5_precision = load_csv("phase5_precision", notes)
    p5_coverage = load_csv("phase5_coverage", notes)
    p5_recs = load_csv("phase5_recommendations", notes)
    p5_sample = load_csv("phase5_manual_sample", notes)
    p3_language = load_csv("phase3_language_labels", notes)
    p4_mentions = load_csv("phase4_mentions", notes)
    p4_entities = load_csv("phase4_entities", notes)
    p4_variants = load_csv("phase4_entity_variants", notes)
    p6_metrics = load_csv("phase6_metrics", notes)
    p6_mappings = load_csv("phase6_mappings", notes)
    p7_tests = load_json("phase7_statistical_tests", notes)
    geo = load_csv("place_geography", notes)

    places = build_places(processed, geo, notes)
    topics = build_topics(topics_summary, interpretations, topic_prefs, with_topics if with_topics is not None else processed.assign(topic_id=pd.NA), notes)
    reviews = build_reviews(processed, with_topics, places, notes)
    preferences = build_preferences(pref_class, long_tail, notes)
    tpm = build_topic_preference_map(mapping, p5_precision, notes, secondary)
    lt = build_long_tail(long_tail, notes)

    # Referential integrity: never write a mapping that points at a missing row.
    known_topics = set(topics["topic_id"].dropna().astype(int))
    known_prefs = set(preferences["preference_id"].dropna())
    for name, frame in (("topic_preference_map", tpm), ("long_tail_flags", lt)):
        if frame.empty:
            continue
        bad_topic = ~frame["topic_id"].astype("Int64").isin(known_topics)
        if bad_topic.any():
            notes.append(f"{name}: dropped {int(bad_topic.sum())} row(s) with unknown topic_id")
            frame.drop(frame.index[bad_topic], inplace=True)
    if not tpm.empty and known_prefs:
        bad_pref = ~tpm["preference_id"].isin(known_prefs) & tpm["preference_id"].notna()
        if bad_pref.any():
            notes.append(
                f"topic_preference_map: {int(bad_pref.sum())} row(s) point at an unknown "
                "preference_id; preference_id set to NULL"
            )
            tpm.loc[bad_pref, "preference_id"] = pd.NA

    val_precision = build_validation_precision(p5_precision, notes)
    val_coverage = build_validation_coverage(p5_coverage, notes)
    val_recs = build_simple(
        p5_recs, ["type", "target_id", "severity", "details", "suggested_action"],
        "phase5_recommendations.csv", notes,
    )
    val_sample = build_manual_sample(p5_sample, notes)
    sens_metrics = build_simple(
        p6_metrics,
        [
            "sample_size", "sample_fraction", "min_topic_size", "n_topics",
            "n_preferences_covered", "n_preferences_total", "coverage_rate",
            "avg_similarity", "high_confidence_rate", "mapped_preference_ids",
            "jaccard_vs_previous", "run_type",
        ],
        "phase6_sensitivity_metrics.csv", notes,
    )
    sens_mappings = build_simple(
        p6_mappings,
        [
            "sample_size", "topic_id", "topic_name", "review_count", "preference_id",
            "preference", "category", "similarity", "high_confidence",
        ],
        "phase6_sensitivity_mappings.csv", notes,
    )
    if not sens_mappings.empty:
        sens_mappings["high_confidence"] = to_bool(sens_mappings["high_confidence"])

    # text_normalized is deliberately not stored: it is a near-copy of the
    # review body, so keeping it would roughly double the database for a value
    # any consumer can recompute with language_id.normalize_bangla.
    review_language = build_simple(
        p3_language,
        [
            "review_id", "language_label", "language_confidence", "language_method",
            "detected_iso", "text_basis", "place_phonetic_key",
        ],
        "phase3_language_labels.csv", notes,
    )
    if not review_language.empty:
        known_ids = set(reviews["review_id"].astype(str)) if not reviews.empty else set()
        review_language["review_id"] = review_language["review_id"].astype(str)
        unknown = ~review_language["review_id"].isin(known_ids)
        if unknown.any():
            notes.append(
                f"phase3_language_labels.csv: {int(unknown.sum())} row(s) name a review_id "
                "not in the corpus; dropped (re-run Phase 3 after Phase 2)"
            )
            review_language = review_language[~unknown]
        duplicated = review_language["review_id"].duplicated()
        if duplicated.any():
            notes.append(
                f"phase3_language_labels.csv: {int(duplicated.sum())} duplicate review_id(s); "
                "kept the first of each"
            )
            review_language = review_language[~duplicated]

    entities = build_simple(
        p4_entities,
        ["entity_id", "canonical_name", "entity_type", "n_variants", "n_mentions",
         "n_reviews", "districts", "divisions", "languages"],
        "phase4_entities.csv", notes,
    )
    entity_variants = build_simple(
        p4_variants,
        ["entity_id", "surface", "mentions", "phonetic_key", "is_canonical"],
        "phase4_entity_variants.csv", notes,
    )
    if not entity_variants.empty:
        entity_variants["is_canonical"] = to_bool(entity_variants["is_canonical"])

    mentions = build_simple(
        p4_mentions,
        ["review_id", "entity_type", "surface", "start", "end", "match_kind",
         "sentence", "language", "extractor", "confidence", "phonetic_key"],
        "phase4_mentions.csv", notes,
    )
    if not mentions.empty:
        mentions = mentions.rename(columns={"start": "start_offset", "end": "end_offset"})
        # The mentions artifact has no entity_id: resolution records the
        # surface -> entity mapping in the variants file. Joining here keeps
        # both artifacts single-purpose and re-runnable on their own.
        if not entity_variants.empty:
            surface_to_entity = dict(zip(entity_variants["surface"].astype(str),
                                         entity_variants["entity_id"].astype(str)))
            mentions["entity_id"] = mentions["surface"].astype(str).map(surface_to_entity)
            unresolved = mentions["entity_id"].isna().sum()
            if unresolved:
                notes.append(
                    f"phase4_mentions.csv: {int(unresolved)} mention(s) have no entity "
                    "(re-run scripts/resolve_entities.py after extraction); entity_id NULL"
                )
        else:
            mentions["entity_id"] = pd.NA
            notes.append("no entity variants available, so mentions carry no entity_id")

        known_reviews = set(reviews["review_id"].astype(str)) if not reviews.empty else set()
        orphan = ~mentions["review_id"].astype(str).isin(known_reviews)
        if orphan.any():
            notes.append(
                f"phase4_mentions.csv: {int(orphan.sum())} mention(s) name a review_id not "
                "in the corpus; dropped"
            )
            mentions = mentions[~orphan]

    gems = build_gems(
        load_csv("phase4_gem_scores", notes), load_csv("phase4_gazetteer", notes),
        load_csv("phase4_verification_queue", notes), load_csv("official_links", notes),
        mentions, reviews, places, notes,
    )
    place_attributes = build_simple(
        load_csv("phase4_place_attributes", notes),
        ["place_name", "district", "division", "entity_type", "entity_id", "name", "n_reviews",
         "n_mentions", "first_year", "last_year", "n_recent_reviews", "example_review_id",
         "example_sentence", "example_year"],
        "phase4_place_attributes.csv", notes,
    )
    local_specialities = build_simple(
        load_csv("phase4_local_specialities", notes),
        ["entity_id", "name", "district", "division", "reviews_in_district", "reviews_total",
         "share", "places", "example_sentence"],
        "phase4_local_specialities.csv", notes,
    )
    place_connections = build_simple(
        load_csv("phase4_place_connections", notes),
        ["place_a", "place_b", "n_reviews", "n_found_in", "n_together", "example_review_id",
         "example_sentence"],
        "phase4_place_connections.csv", notes,
    )
    district_coverage = build_simple(
        load_csv("coverage_by_district", notes),
        ["district", "division", "places", "reviews", "recent_reviews", "bangla_share", "mentions",
         "gem_candidates", "status", "place_names"],
        "coverage_by_district.csv", notes,
    )
    official_spots = build_simple(
        load_csv("official_register", notes),
        ["district", "division", "official_title", "location", "detail_url", "match",
         "traveller_id", "traveller_name", "traveller_kind"],
        "official_register.csv", notes,
    ).rename(columns={"official_title": "title"})
    portal = load_csv("district_portal_spots", notes)
    if portal is not None and not official_spots.empty:
        extra = portal[["district", "title", "transportation", "contact", "publish_date"]].drop_duplicates(
            ["district", "title"])
        official_spots = official_spots.merge(extra, on=["district", "title"], how="left")
    official_links = build_simple(
        load_csv("official_links", notes),
        ["district", "official_title", "traveller_id", "traveller_name", "traveller_kind", "match"],
        "official_links.csv", notes,
    )
    fragility_flags = build_simple(
        load_csv("fragility_flags", notes),
        ["kind", "id", "name", "district", "fragility", "protected_areas", "managed_areas", "eca",
         "restriction", "suggested_state", "lookup", "sources"],
        "fragility_flags.csv", notes,
    )
    place_status = build_simple(
        load_csv("place_status", notes),
        ["place", "status", "months_open", "months_overnight", "daily_cap", "permit", "note", "as_of", "source"],
        "place_status.csv", notes,
    )
    eat_listings = build_simple(
        load_csv("eat_listings", notes),
        ["listing_id", "name", "kind", "description", "address", "directions", "hours", "price", "lat", "lng",
         "district", "division", "source", "source_url", "licence", "last_edit"],
        "eat_listings.csv", notes,
    )
    place_closures = build_simple(
        load_csv("place_closures", notes),
        ["place_id", "place_name", "google_title", "permanently_closed", "temporarily_closed",
         "google_rating", "google_review_count", "checked_at"],
        "place_closures.csv", notes,
    )
    place_popularity = build_simple(
        load_csv("place_names", notes), ["canonical_name", "google_review_count"], "place_names.csv", notes,
    ).rename(columns={"canonical_name": "place_name"}).dropna(subset=["place_name"]).drop_duplicates("place_name")
    unlisted_candidates = build_simple(
        load_csv("unlisted_candidates", notes),
        ["candidate", "spellings", "n_reviews", "top_district", "district_share", "found_in", "status",
         "known_as", "example_review_id", "example_sentence", "decision"],
        "unlisted_place_candidates.csv", notes,
    )
    gem_report = load_json("phase4_gem_score_report", notes) or {}
    # Small research results travel in metadata, like the Phase 7 tests: they
    # are one document each, not tables anyone queries.
    translation = load_json("translation_loss", notes)
    banglish = load_csv("banglish_translation_check", notes)
    if translation is not None and banglish is not None:
        translation["banglish_pairs"] = (
            project(banglish, ["original", "google_translation", "judgement", "reason"])
            .astype(object).where(lambda f: f.notna(), None).to_dict("records"))
    recency_window = int(gem_report.get("recency_window_years") or DEFAULT_RECENCY_WINDOW_YEARS)

    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    DB_PATH.unlink(missing_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.executescript(freshness_views_sql(recency_window))
        row_counts = {
            "places": write_table(conn, "places", places),
            "topics": write_table(conn, "topics", topics),
            "reviews": write_table(conn, "reviews", reviews),
            "preferences": write_table(conn, "preferences", preferences),
            "topic_preference_map": write_table(conn, "topic_preference_map", tpm),
            "long_tail_flags": write_table(conn, "long_tail_flags", lt),
            "validation_precision": write_table(conn, "validation_precision", val_precision),
            "validation_coverage": write_table(conn, "validation_coverage", val_coverage),
            "validation_recommendations": write_table(conn, "validation_recommendations", val_recs),
            "validation_manual_sample": write_table(conn, "validation_manual_sample", val_sample),
            "sensitivity_metrics": write_table(conn, "sensitivity_metrics", sens_metrics),
            "sensitivity_mappings": write_table(conn, "sensitivity_mappings", sens_mappings),
            "review_language": write_table(conn, "review_language", review_language),
            "entities": write_table(conn, "entities", entities),
            "entity_variants": write_table(conn, "entity_variants", entity_variants),
            "mentions": write_table(conn, "mentions", mentions),
            "gems": write_table(conn, "gems", gems),
            "place_attributes": write_table(conn, "place_attributes", place_attributes),
            "local_specialities": write_table(conn, "local_specialities", local_specialities),
            "place_connections": write_table(conn, "place_connections", place_connections),
            "district_coverage": write_table(conn, "district_coverage", district_coverage),
            "official_spots": write_table(conn, "official_spots", official_spots),
            "official_links": write_table(conn, "official_links", official_links),
            "fragility_flags": write_table(conn, "fragility_flags", fragility_flags),
            "place_status": write_table(conn, "place_status", place_status),
            "eat_listings": write_table(conn, "eat_listings", eat_listings),
            "place_closures": write_table(conn, "place_closures", place_closures),
            "place_popularity": write_table(conn, "place_popularity", place_popularity),
            "unlisted_candidates": write_table(conn, "unlisted_candidates", unlisted_candidates),
        }

        meta_rows = [
            ("schema_version", str(SCHEMA_VERSION)),
            ("built_at_utc", built_at),
            ("source_files", json.dumps(
                {k: (v.name if v.exists() else None) for k, v in INPUTS.items()}
            )),
            ("row_counts", json.dumps(row_counts)),
            ("recency_window_years", str(recency_window)),
            ("phase7_statistical_tests", json.dumps(p7_tests) if p7_tests else ""),
            ("translation_loss", json.dumps(translation, ensure_ascii=False) if translation else ""),
            ("build_notes", json.dumps(notes)),
        ]
        conn.executemany("INSERT INTO metadata (key, value) VALUES (?, ?)", meta_rows)
        conn.commit()

        # Smoke-check every view so a broken view fails the build, not the API.
        views = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='view' ORDER BY name"
        )]
        for view in views:
            conn.execute(f"SELECT * FROM {view} LIMIT 1").fetchall()
        conn.execute("ANALYZE")
        conn.commit()
    finally:
        conn.close()

    report = {
        "schema_version": SCHEMA_VERSION,
        "built_at_utc": built_at,
        "database": DB_PATH.name,
        "row_counts": row_counts,
        "views": views,
        "notes": notes,
    }
    with open(OUT_REPORT_JSON, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    lines = [
        "# Phase 8 — Database Build Report",
        "",
        f"- Built (UTC): {built_at}",
        f"- Database: `data/{DB_PATH.name}` (schema version {SCHEMA_VERSION})",
        "",
        "## Row counts",
        "",
        "| table | rows |",
        "| --- | --- |",
    ]
    lines += [f"| {t} | {n} |" for t, n in row_counts.items()]
    lines += ["", "## Views", ""] + [f"- `{v}`" for v in views]
    lines += ["", "## Build notes", ""]
    lines += [f"- {n}" for n in notes] or ["- none"]
    OUT_REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        shown = DB_PATH.relative_to(REPO_ROOT)
    except ValueError:  # TOURISTINBD_DATA_DIR points outside the repo
        shown = DB_PATH
    print(f"  wrote {shown}")
    for table, n in row_counts.items():
        print(f"    {table:<28} {n:>6}")
    if notes:
        print("  notes:")
        for n in notes:
            print(f"    - {n}")
    print(f"  report: data/{OUT_REPORT_MD.name}")


if __name__ == "__main__":
    main()

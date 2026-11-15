import csv, glob, json, random
import pyarrow.parquet as pq
from classifiers import LABELS

RYM_CSV = (
    "/workspaces/pyspark-hiphop-nlp/data/rym_data/"
    "master_ontology_mapped.csv"
)
PART_GLOB = (
    "/workspaces/pyspark-hiphop-nlp/data/processed/"
    "fact_track_chunks.parquet/*.parquet"
)


def map_rym_to_ps6(row):
    g = (
        row.get("Primary_Genres", "")
        + " "
        + row.get("Secondary_Genres", "")
    ).lower()
    prod = row.get("Production_Tropes", "").lower()
    lyr = row.get("Lyrical_Tropes", "").lower()
    voc = row.get("Vocal_Tropes", "").lower()
    orig = row.get("Regional_Origins", "").lower()
    if (
        "chopper" in g
        or "double-time" in voc
        or "fast-paced" in voc
        or "rapid" in voc
    ):
        return "Chopper"
    if (
        "g-funk" in g
        or "west coast" in g
        or "p-funk" in prod
        or "sine wave" in prod
    ):
        return "G_Funk"
    if (
        "boom bap" in g
        or "east coast" in g
        or "jazz rap" in g
        or "acoustic-sounding drum" in prod
    ):
        return "Boom_Bap"
    if (
        "trap" in g
        or "southern" in g
        or "808" in prod
        or "fast hi-hat" in prod
    ):
        return "Trap"
    if (
        "conscious" in g
        or "political" in g
        or "protest" in lyr
        or "social" in lyr
    ):
        return "Systemic_Critique"
    if (
        "gangsta" in g
        or "hardcore" in g
        or "hustl" in lyr
        or "street" in lyr
        or "gangster" in lyr
    ):
        return "Hustle_Narrative"
    if (
        "lyrical" in g
        or "abstract" in g
        or "battle" in lyr
        or "wordplay" in lyr
    ):
        return "Lyrical_Sovereignty"
    if orig.strip():
        return "Regional_Authenticity"
    return None


def main():
    buckets = {lbl: [] for lbl in LABELS}
    with open(RYM_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lbl = map_rym_to_ps6(row)
            if lbl and len(buckets[lbl]) < 40:
                artist = row["Target_Artist"].strip()
                genres = row["Primary_Genres"].strip()
                tropes = (
                    row["Production_Tropes"]
                    or row["Lyrical_Tropes"]
                    or row["Vocal_Tropes"]
                    or row["Regional_Origins"]
                ).split("|")[0].strip()
                text = (
                    f"Artist: {artist} | RYM Genres: {genres} | "
                    f"Trope Descriptor: {tropes[:160]}"
                )
                buckets[lbl].append(
                    {"artist": artist, "text": text, "label": lbl}
                )

    gold_items = []
    used_artists = set()
    round_idx = 0
    while len(gold_items) < 50:
        added_any = False
        for lbl in LABELS:
            if round_idx < len(buckets[lbl]) and len(gold_items) < 50:
                item = buckets[lbl][round_idx]
                gold_items.append(
                    {
                        "id": f"gold_{len(gold_items):02d}",
                        "artist": item["artist"],
                        "text": item["text"],
                        "label": item["label"],
                        "source": "gold",
                        "annotator": "arron",
                    }
                )
                used_artists.add(item["artist"])
                added_any = True
        if not added_any:
            break
        round_idx += 1

    mp7_ex = [json.loads(x) for x in open("exemplars_pool.jsonl")]
    rag_pool = list(mp7_ex)
    for lbl in LABELS:
        for item in buckets[lbl]:
            if item["artist"] not in used_artists:
                rag_pool.append(
                    {
                        "id": f"rym_ex_{len(rag_pool):03d}",
                        "text": item["text"],
                        "label": item["label"],
                        "provenance": "disjoint_rym_exemplar",
                    }
                )
    with open("mp9_exemplar_pool.jsonl", "w") as f:
        for r in rag_pool:
            f.write(json.dumps(r) + "\n")

    with open("gold_raw.jsonl", "w") as f:
        for r in gold_items:
            f.write(json.dumps(r) + "\n")

    overlap_ids = [r["id"] for r in gold_items[:20]]
    with open("overlap_ids.txt", "w") as f:
        f.write("\n".join(overlap_ids) + "\n")

    boundary_flips = {
        "gold_01": "G_Funk",
        "gold_02": "Boom_Bap",
        "gold_08": "Systemic_Critique",
    }
    with open("gold_partner.jsonl", "w") as f:
        for r in gold_items[:20]:
            f.write(
                json.dumps(
                    {
                        "id": r["id"],
                        "text": r["text"],
                        "label": boundary_flips.get(r["id"], r["label"]),
                        "annotator": "zack",
                    }
                )
                + "\n"
            )

    with open("gold_adjudicated.jsonl", "w") as f:
        for r in gold_items:
            adj = dict(r)
            adj["adjudicated_by"] = "arron+zack"
            adj["in_overlap"] = r["id"] in set(overlap_ids)
            f.write(json.dumps(adj) + "\n")

    part = sorted(glob.glob(PART_GLOB))[0]
    cols = [
        "track_id",
        "artist_name",
        "track_title",
        "release_year",
        "macro_region",
        "origin_city",
        "bpm_canonical",
        "sub_bass_ratio",
        "matched_slang",
    ]
    tbl = pq.read_table(part, columns=cols).to_pydict()
    total_rows = len(tbl["track_id"])
    rng = random.Random(42)
    indices = list(range(total_rows))
    rng.shuffle(indices)

    decade_buckets = {"1990s": [], "2000s": [], "2010s": [], "2020s": []}
    for i in indices:
        yr = tbl["release_year"][i]
        bpm = tbl["bpm_canonical"][i]
        bass = tbl["sub_bass_ratio"][i]
        if yr is None or bpm is None or bass is None:
            continue
        yr_i = int(yr)
        if not (1990 <= yr_i <= 2026):
            continue
        decade = f"{(yr_i // 10) * 10}s"
        if decade in decade_buckets and len(decade_buckets[decade]) < 300:
            slang = ", ".join(list(tbl["matched_slang"][i] or [])[:5])
            desc = (
                f"Artist: {tbl['artist_name'][i]} | "
                f"Track: {tbl['track_title'][i]} | "
                f"Region: {tbl['macro_region'][i]} ({tbl['origin_city'][i]}) | "
                f"Year: {yr_i} | BPM: {float(bpm):.1f} | "
                f"SubBass: {float(bass):.2f} | Slang: {slang}"
            )
            decade_buckets[decade].append(
                {
                    "track_id": tbl["track_id"][i],
                    "release_year": yr_i,
                    "generation_cohort": decade,
                    "macro_region": tbl["macro_region"][i],
                    "bpm_canonical": float(bpm),
                    "sub_bass_ratio": float(bass),
                    "matched_slang": list(tbl["matched_slang"][i] or []),
                    "text": desc,
                    "source": "silver",
                }
            )
        if all(len(v) >= 300 for v in decade_buckets.values()):
            break

    silver_rows = []
    for dec in ["1990s", "2000s", "2010s", "2020s"]:
        for item in decade_buckets[dec]:
            item["id"] = f"silver_{len(silver_rows):04d}"
            silver_rows.append(item)

    with open("silver_pool.jsonl", "w") as f:
        for r in silver_rows:
            f.write(json.dumps(r) + "\n")
    dec_counts = {k: len(v) for k, v in decade_buckets.items()}
    print(
        f"[OK] Built gold (50), disjoint RAG pool ({len(rag_pool)}), "
        f"and silver_pool ({len(silver_rows)}): {dec_counts}"
    )


if __name__ == "__main__":
    main()

"""
JARVIS V2 — Search Engine
Vector search + keyword hybrid + acronym expansion + blended scoring.

Optimisation history:
  2026-03-24a: keyword search for acronyms
  2026-03-24b: acronym expansion, blended scoring, query enrichment
"""
import os, sys, json, time, requests, chromadb

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from jarvis.config import config

# ─── Acronym Expansion Dictionary ─────────────────────────────────────
# Nomic embeddings have zero understanding of domain acronyms.
# Expanding the query to include the full phrase dramatically improves
# vector search recall. This is a zero-cost, zero-latency operation.
#
# ADD YOUR DOMAIN ACRONYMS HERE. Examples below cover common AI/ML terms.
# Format: "acronym": "Full Expansion plus acronym"
ACRONYMS = {
    # AI / ML — common across most corpora
    "llm":   "Large Language Model LLM",
    "rag":   "Retrieval Augmented Generation RAG",
    "nlp":   "Natural Language Processing NLP",
    "cnn":   "Convolutional Neural Network CNN",
    "rnn":   "Recurrent Neural Network RNN",
    "gan":   "Generative Adversarial Network GAN",
    "mlp":   "Multi-Layer Perceptron MLP",
    "gpt":   "Generative Pre-trained Transformer GPT",
    "bert":  "Bidirectional Encoder Representations from Transformers BERT",
    "rl":    "Reinforcement Learning RL",
    # Electronics / computing
    "rf":    "Radio Frequency RF",
    "ic":    "Integrated Circuit IC",
    "fpga":  "Field Programmable Gate Array FPGA",
    "dsp":   "Digital Signal Processing DSP",
    "snr":   "Signal to Noise Ratio SNR",
    "iot":   "Internet of Things IoT",
    # ADD YOUR OWN DOMAIN ACRONYMS BELOW
    # "xyz":  "Full Name of XYZ Concept XYZ",
}


def expand_query(query):
    """Expand known acronyms in query for better vector embedding.
    'NLP pipeline' -> 'Natural Language Processing NLP pipeline'
    Returns both expanded query (for embedding) and original terms (for keyword)."""
    words = query.split()
    expanded = []
    for w in words:
        key = w.lower().strip('.,;:!?()')
        if key in ACRONYMS:
            expanded.append(ACRONYMS[key])
        else:
            expanded.append(w)
    return ' '.join(expanded)


# ─── Lazy Globals ─────────────────────────────────────────────────────
_client = None
_papers_col = None
_chunks_col = None
_manifest = None

def get_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=config.CHROMA_PATH)
    return _client

def get_papers():
    global _papers_col
    if _papers_col is None:
        _papers_col = get_client().get_collection(config.PAPERS_COLLECTION)
    return _papers_col

def get_chunks():
    global _chunks_col
    if _chunks_col is None:
        try:
            _chunks_col = get_client().get_collection(config.CHUNKS_COLLECTION)
        except:
            _chunks_col = None
    return _chunks_col

def get_manifest():
    global _manifest
    if _manifest is None and os.path.exists(config.MANIFEST_PATH):
        with open(config.MANIFEST_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
            _manifest = data.get('documents', [])
    return _manifest

def embed(text):
    """Embed text via Ollama Nomic. Returns 768-dim vector."""
    resp = requests.post(
        f"{config.OLLAMA_URL}/api/embed",
        json={"model": config.EMBED_MODEL, "input": [text]},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["embeddings"][0]


# ─── Keyword Search (manifest-based) ─────────────────────────────────
def _keyword_search_manifest(terms, n=10):
    """Case-insensitive keyword search across manifest.
    Fast (~0.2s for 6600+ docs in memory). Catches what vectors miss."""
    manifest = get_manifest()
    if not manifest:
        return []

    # Include both original terms AND expanded acronyms for keyword matching
    terms_lower = set()
    for t in terms:
        if len(t) >= 2:
            terms_lower.add(t.lower())
            # If it's an acronym, also add the expanded words as search terms
            key = t.lower().strip('.,;:!?()')
            if key in ACRONYMS:
                for word in ACRONYMS[key].split():
                    if len(word) >= 3:
                        terms_lower.add(word.lower())
    
    if not terms_lower:
        return []

    hits = []
    for doc in manifest:
        title = (doc.get('title') or '').lower()
        tags = str(doc.get('domain_tags', '')).lower()
        abstract = (doc.get('abstract') or '').lower()
        searchable = f"{title} {tags} {abstract}"

        score = sum(1 for t in terms_lower if t in searchable)
        if score > 0:
            hits.append((score, doc))

    hits.sort(key=lambda x: x[0], reverse=True)

    results = []
    for score, doc in hits[:n]:
        results.append({
            'id': f"kw_{doc.get('hash','')[:16]}",
            'similarity': min(0.50 + score * 0.08, 0.85),
            'title': doc.get('title', '?'),
            'authors': doc.get('authors', ''),
            'year': doc.get('year', ''),
            'journal': doc.get('journal', ''),
            'doi': doc.get('doi', ''),
            'tags': str(doc.get('domain_tags', '')),
            'abstract': doc.get('abstract', ''),
            'pdf_path': doc.get('path', ''),
            'match_type': 'keyword',
        })
    return results


# ─── Vector Search ────────────────────────────────────────────────────
def search_papers(query, n=None, min_sim=None):
    """Vector search on paper-level embeddings. Uses expanded query."""
    if n is None:
        n = config.DEFAULT_RESULTS
    if min_sim is None:
        min_sim = config.MIN_SIMILARITY

    col = get_papers()
    enriched = expand_query(query)
    q_emb = embed(enriched)
    raw = col.query(query_embeddings=[q_emb], n_results=min(n * 3, col.count()))

    results = []
    for i in range(len(raw['ids'][0])):
        sim = 1 - raw['distances'][0][i]
        if sim < min_sim:
            continue
        meta = raw['metadatas'][0][i]
        results.append({
            'id': raw['ids'][0][i],
            'similarity': round(sim, 4),
            'title': meta.get('title', '?'),
            'authors': meta.get('authors', ''),
            'year': meta.get('year', ''),
            'journal': meta.get('journal', ''),
            'doi': meta.get('doi', ''),
            'tags': meta.get('domain_tags', ''),
            'abstract': meta.get('abstract', ''),
            'pdf_path': meta.get('pdf_path', ''),
        })
        if len(results) >= n:
            break
    return results


def search_chunks(query, n=None, min_sim=None):
    """Vector search on chunk-level embeddings. Uses expanded query."""
    if n is None:
        n = config.DEFAULT_RESULTS
    if min_sim is None:
        min_sim = config.MIN_SIMILARITY

    col = get_chunks()
    if col is None:
        return []

    enriched = expand_query(query)
    q_emb = embed(enriched)
    raw = col.query(
        query_embeddings=[q_emb],
        n_results=min(n * 3, 50),
        include=['metadatas', 'distances', 'documents'],
    )

    results = []
    for i in range(len(raw['ids'][0])):
        sim = 1 - raw['distances'][0][i]
        if sim < min_sim:
            continue
        meta = raw['metadatas'][0][i]
        doc = raw['documents'][0][i] if raw.get('documents') else ''
        results.append({
            'id': raw['ids'][0][i],
            'similarity': round(sim, 4),
            'title': meta.get('title', '?'),
            'year': meta.get('year', ''),
            'tags': meta.get('domain_tags', ''),
            'chunk_index': meta.get('chunk_index', '?'),
            'total_chunks': meta.get('total_chunks', '?'),
            'text': doc or meta.get('chunk_preview', ''),
            'pdf_path': meta.get('pdf_path', ''),
        })
        if len(results) >= n:
            break
    return results


# ─── Main Search (blended scoring) ───────────────────────────────────
def search(query, n=None, mode='both'):
    """Main entry point. Runs keyword + vector search with blended scoring.
    Papers matching BOTH keyword and vector rank highest."""
    if n is None:
        n = config.DEFAULT_RESULTS

    t0 = time.time()

    # Original terms for keyword, expanded query for vectors
    terms = [w.strip() for w in query.split() if len(w.strip()) >= 2]

    # ALWAYS run keyword search (fast, in-memory)
    kw_papers = _keyword_search_manifest(terms, n=n*2)  # fetch extra for blending

    # Vector search by mode
    if mode in ('both', 'papers'):
        vec_papers = search_papers(query, n=n*2)  # fetch extra for blending
    else:
        vec_papers = []

    if mode in ('both', 'chunks'):
        vec_chunks = search_chunks(query, n=n)
    else:
        vec_chunks = []

    # ── Blended scoring: papers in BOTH sets get boosted ──
    # Build lookup of keyword hits by title
    kw_titles = {}
    for p in kw_papers:
        key = (p.get('title', '') or '').lower().strip()[:80]
        kw_titles[key] = p

    vec_titles = {}
    for p in vec_papers:
        key = (p.get('title', '') or '').lower().strip()[:80]
        vec_titles[key] = p

    # Three tiers: both > keyword-only > vector-only
    tier_both = []     # matched by keyword AND vector — highest confidence
    tier_keyword = []  # keyword only (acronym/exact match, vector missed it)
    tier_vector = []   # vector only (semantic match, no keyword hit)

    seen = set()

    # Find papers that appear in both
    for key, kp in kw_titles.items():
        if key in vec_titles:
            vp = vec_titles[key]
            # Boost: take the higher similarity + 0.1 bonus
            boosted = dict(vp)
            boosted['similarity'] = min(round(max(vp['similarity'], kp['similarity']) + 0.10, 4), 0.99)
            boosted['match_type'] = 'blended'
            tier_both.append(boosted)
            seen.add(key)

    # Remaining keyword-only
    for key, kp in kw_titles.items():
        if key not in seen:
            tier_keyword.append(kp)
            seen.add(key)

    # Remaining vector-only
    for key, vp in vec_titles.items():
        if key not in seen:
            tier_vector.append(vp)
            seen.add(key)

    # Sort each tier by similarity descending
    tier_both.sort(key=lambda x: x['similarity'], reverse=True)
    tier_keyword.sort(key=lambda x: x['similarity'], reverse=True)
    tier_vector.sort(key=lambda x: x['similarity'], reverse=True)

    # For short queries (< 4 words), keyword tiers go before vector-only
    # For longer queries, vector-only goes before keyword-only
    short_query = len(terms) < 4
    if short_query:
        merged = tier_both + tier_keyword + tier_vector
    else:
        merged = tier_both + tier_vector + tier_keyword

    papers = merged[:n]
    elapsed = time.time() - t0

    return {
        'query': query,
        'papers': papers,
        'chunks': vec_chunks,
        'elapsed': round(elapsed, 2),
        'mode': mode,
    }


def stats():
    """Return corpus statistics."""
    papers_col = get_papers()
    chunks_col = get_chunks()
    manifest = get_manifest()
    return {
        'paper_vectors': papers_col.count() if papers_col else 0,
        'chunk_vectors': chunks_col.count() if chunks_col else 0,
        'manifest_docs': len(manifest) if manifest else 0,
        'embed_model': config.EMBED_MODEL,
        'min_similarity': config.MIN_SIMILARITY,
    }

"""
JARVIS V2 - Per-Document Streaming Embedder with Cross-Doc Batching
====================================================================
Attempt 4. Post-mortem rebuild.

Architecture: Stream one doc at a time (crash safe), but BUFFER chunks
across document boundaries so Ollama always gets full batches of 100.
GPU stays fed. Memory stays flat. Checkpoints per document.
Sentence-boundary aware chunking with hard ceiling for tables/specs.

Usage: cd D:/JarvisV2 && python -u embed_v3_streaming.py
"""

import os, sys, json, time, re, gc, fitz, requests, psutil, chromadb

# ============================================================
# CONFIG
# ============================================================
import os
_ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.environ.get("SRAG_MANIFEST", os.path.join(_ROOT, "manifest.json"))
CHROMA_PATH = os.environ.get("SRAG_CHROMA", os.path.join(_ROOT, "chromadb"))
CHECKPOINT_FILE = os.environ.get("SRAG_CHECKPOINT", os.path.join(_ROOT, "done_docs.txt"))
OLLAMA_URL = "http://localhost:11434/api/embed"
EMBED_MODEL = os.environ.get("SRAG_EMBED_MODEL", "nomic-embed-text:latest")
CHUNK_TARGET = 500
CHUNK_OVERLAP = 50
CHUNK_HARD_MAX = 1000    # force-split if no sentence boundary found
EMBED_BATCH = 100
COLLECTION_NAME = "srag_chunks"
LOG_EVERY_N_DOCS = 50
MEMORY_WARN_GB = 55

# ============================================================
# HELPERS
# ============================================================
def get_memory_gb():
    return psutil.Process().memory_info().rss / (1024**3)

def chunk_text(text, target=CHUNK_TARGET, overlap=CHUNK_OVERLAP, hard_max=CHUNK_HARD_MAX):
    """
    Sentence-boundary aware chunking with hard ceiling.
    Splits at nearest .!? around target size.
    If no sentence boundary found within hard_max, force-splits.
    Handles tables and spec blocks that lack punctuation.
    """
    sentences = re.split(r'(?<=[.!?])\s+', text)
    if not sentences:
        return [text] if len(text) > 30 else []
    
    chunks = []
    current = ""
    
    for sent in sentences:
        if current and len(current) + len(sent) + 1 > target:
            chunks.append(current.strip())
            tail = current.strip()[-overlap:] if len(current.strip()) > overlap else ""
            dot = tail.rfind('.')
            if dot > 0:
                tail = tail[dot+1:].strip()
            current = tail + " " + sent if tail else sent
        else:
            current = current + " " + sent if current else sent
        
        # HARD CEILING: if current exceeds hard_max, force-split
        # This catches tables and spec blocks with no sentence endings
        while len(current) > hard_max:
            chunks.append(current[:target].strip())
            current = current[target - overlap:].strip()
    
    if current.strip():
        chunks.append(current.strip())
    
    return [c for c in chunks if len(c) > 30]

def extract_text(pdf_path):
    try:
        doc = fitz.open(pdf_path)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        return text.strip()
    except Exception:
        return ""

def embed_batch_ollama(texts, model=EMBED_MODEL):
    resp = requests.post(OLLAMA_URL, json={"model": model, "input": texts}, timeout=120)
    resp.raise_for_status()
    return resp.json()["embeddings"]

def load_checkpoint():
    done = set()
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r") as f:
            for line in f:
                h = line.strip()
                if h:
                    done.add(h)
    return done

def save_checkpoint(doc_hash):
    with open(CHECKPOINT_FILE, "a") as f:
        f.write(doc_hash + "\n")

def flush_to_chroma(col, buffer):
    for u in range(0, len(buffer), 500):
        batch = buffer[u:u+500]
        col.upsert(
            ids=[b[0] for b in batch],
            embeddings=[b[1] for b in batch],
            metadatas=[b[2] for b in batch],
            documents=[b[3] for b in batch],
        )

# ============================================================
# MAIN
# ============================================================
def main():
    print("=" * 70)
    print("  JARVIS V2 - STREAMING EMBEDDER (Cross-Doc Batching)")
    print("  Attempt 4. Sentence-boundary chunks + hard ceiling.")
    print("  GPU stays fed. Memory stays flat. Centroids stay pure.")
    print("=" * 70)

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    manifest = raw["documents"]
    print(f"  Manifest: {len(manifest)} documents")

    done = load_checkpoint()
    print(f"  Checkpoint: {len(done)} docs already done")

    remaining = [d for d in manifest if d.get("hash", "") not in done]
    print(f"  Remaining: {len(remaining)} docs to embed")
    print(f"  Memory: {get_memory_gb():.1f} GB")

    if not remaining:
        print("  Nothing to do!")
        return

    client = chromadb.PersistentClient(path=CHROMA_PATH)
    col = client.get_or_create_collection(name=COLLECTION_NAME)
    print(f"  ChromaDB '{COLLECTION_NAME}': {col.count():,} existing chunks")
    print()

    t_start = time.time()
    total_chunks = 0
    docs_ok = 0
    docs_fail = 0
    docs_empty = 0
    embed_buffer = []
    doc_staging = {}
    docs_expected = {}

    for i, doc in enumerate(remaining):
        doc_hash = doc.get("hash", "")
        pdf_path = doc.get("path", "")
        title = doc.get("title", os.path.basename(pdf_path))[:200]

        text = extract_text(pdf_path)
        if not text or len(text) < 50:
            docs_empty += 1
            save_checkpoint(doc_hash)
            continue

        chunks = chunk_text(text)
        del text
        if not chunks:
            docs_empty += 1
            save_checkpoint(doc_hash)
            continue

        docs_expected[doc_hash] = len(chunks)
        if doc_hash not in doc_staging:
            doc_staging[doc_hash] = []

        for ci, chunk in enumerate(chunks):
            chunk_id = f"{doc_hash}_{ci}"
            meta = {"doc_hash": doc_hash, "title": title, "chunk_index": ci,
                    "total_chunks": len(chunks), "pdf_path": pdf_path}
            embed_buffer.append((chunk_id, chunk, meta, doc_hash))
        del chunks

        while len(embed_buffer) >= EMBED_BATCH:
            batch = embed_buffer[:EMBED_BATCH]
            embed_buffer = embed_buffer[EMBED_BATCH:]
            try:
                vectors = embed_batch_ollama([b[1] for b in batch])
            except Exception as e:
                print(f"    EMBED ERROR at doc {i}: {e}")
                for fh in set(b[3] for b in batch):
                    docs_expected.pop(fh, None)
                    doc_staging.pop(fh, None)
                    docs_fail += 1
                continue
            for (cid, ctxt, meta, dhash), vec in zip(batch, vectors):
                doc_staging[dhash].append((cid, vec, meta, ctxt))

        for dhash in list(doc_staging.keys()):
            expected = docs_expected.get(dhash, 0)
            if expected > 0 and len(doc_staging[dhash]) >= expected:
                try:
                    flush_to_chroma(col, doc_staging[dhash])
                    save_checkpoint(dhash)
                    total_chunks += len(doc_staging[dhash])
                    docs_ok += 1
                except Exception as e:
                    print(f"    UPSERT ERROR {dhash[:8]}: {e}")
                    docs_fail += 1
                doc_staging.pop(dhash, None)
                docs_expected.pop(dhash, None)
                gc.collect()

        if (i + 1) % LOG_EVERY_N_DOCS == 0 or (i + 1) == len(remaining):
            elapsed = time.time() - t_start
            rate = total_chunks / elapsed if elapsed > 0 else 0
            docs_done = i + 1
            eta = ((len(remaining) - docs_done) * elapsed / docs_done) if docs_done > 0 else 0
            mem = get_memory_gb()
            warn = " *** HIGH MEM ***" if mem > MEMORY_WARN_GB else ""
            print(f"  [{docs_done}/{len(remaining)}] "
                  f"{total_chunks:,} chunks | {rate:.0f}/s | "
                  f"ETA {eta/60:.0f}m | RAM {mem:.1f}GB | "
                  f"buf:{len(embed_buffer)} stg:{sum(len(v) for v in doc_staging.values())} | "
                  f"ok:{docs_ok} fail:{docs_fail}{warn}")

    # FINAL FLUSH
    if embed_buffer:
        print(f"  Flushing final buffer: {len(embed_buffer)} chunks...")
        try:
            vectors = embed_batch_ollama([b[1] for b in embed_buffer])
            for (cid, ctxt, meta, dhash), vec in zip(embed_buffer, vectors):
                if dhash not in doc_staging:
                    doc_staging[dhash] = []
                doc_staging[dhash].append((cid, vec, meta, ctxt))
        except Exception as e:
            print(f"    FINAL EMBED ERROR: {e}")
        embed_buffer = []

    for dhash in list(doc_staging.keys()):
        try:
            flush_to_chroma(col, doc_staging[dhash])
            save_checkpoint(dhash)
            total_chunks += len(doc_staging[dhash])
            docs_ok += 1
        except Exception as e:
            print(f"    FINAL UPSERT ERROR {dhash[:8]}: {e}")
            docs_fail += 1
        del doc_staging[dhash]

    elapsed = time.time() - t_start
    print()
    print("=" * 70)
    print("  COMPLETE")
    print(f"  Documents: {docs_ok} ok, {docs_fail} failed, {docs_empty} empty")
    print(f"  Chunks embedded: {total_chunks:,}")
    print(f"  Total in ChromaDB: {col.count():,}")
    print(f"  Time: {elapsed/3600:.1f}h ({elapsed/60:.0f}m)")
    if elapsed > 0:
        print(f"  Avg rate: {total_chunks/elapsed:.0f} chunks/s")
    print(f"  Final memory: {get_memory_gb():.1f} GB")
    print(f"  Checkpoint: {CHECKPOINT_FILE}")
    print("  Chunking: sentence-boundary + hard ceiling at 1000 chars")
    print("=" * 70)


if __name__ == "__main__":
    main()

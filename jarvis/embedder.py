"""
JARVIS V2 — Embedder
Builds ChromaDB collections from the manifest.
Two passes: paper-level (metadata) and chunk-level (full-text paragraphs).

Usage:
    python -m jarvis.embedder --papers          # embed paper-level only (fast, ~2 min)
    python -m jarvis.embedder --chunks          # embed chunk-level only (slow, ~12 hrs)
    python -m jarvis.embedder --all             # both passes
    python -m jarvis.embedder --rebuild         # wipe and rebuild from scratch
"""
import os, sys, json, time, requests, chromadb

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None
    print("  [WARN] PyMuPDF not installed. Chunk embedding requires: pip install pymupdf")

from jarvis.config import config


def embed_batch(texts, model=None):
    """Embed a list of texts via Ollama. Returns list of vectors."""
    if model is None:
        model = config.EMBED_MODEL
    vectors = []
    for text in texts:
        resp = requests.post(
            f"{config.OLLAMA_URL}/api/embed",
            json={"model": model, "input": [text]},
            timeout=60,
        )
        resp.raise_for_status()
        vectors.append(resp.json()["embeddings"][0])
    return vectors


def load_manifest():
    """Load the crawler manifest."""
    with open(config.MANIFEST_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['documents']


def build_papers(manifest=None, rebuild=False):
    """Embed paper-level: title + abstract + tags for each document."""
    if manifest is None:
        manifest = load_manifest()
    
    client = chromadb.PersistentClient(path=config.CHROMA_PATH)
    
    if rebuild:
        try:
            client.delete_collection(config.PAPERS_COLLECTION)
        except:
            pass
    
    col = client.get_or_create_collection(
        name=config.PAPERS_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    
    existing = col.count()
    if existing > 0 and not rebuild:
        print(f"  Papers collection already has {existing} entries. Use --rebuild to wipe.")
        return
    
    print(f"  Embedding {len(manifest)} papers...")
    t0 = time.time()
    
    batch_ids = []
    batch_embeddings = []
    batch_metadatas = []
    errors = 0
    
    for i, doc in enumerate(manifest):
        # Build embedding text
        parts = []
        if doc.get('title'):
            parts.append(f"Title: {doc['title']}")
        if doc.get('authors'):
            parts.append(f"Authors: {doc['authors']}")
        if doc.get('journal'):
            parts.append(f"Journal: {doc['journal']}")
        if doc.get('year'):
            parts.append(f"Year: {doc['year']}")
        if doc.get('abstract'):
            parts.append(f"Abstract: {doc['abstract'][:500]}")
        if doc.get('domain_tags'):
            tags = doc['domain_tags'] if isinstance(doc['domain_tags'], str) else ', '.join(doc['domain_tags'])
            parts.append(f"Tags: {tags}")
        
        embed_text = '\n'.join(parts)
        if len(embed_text.strip()) < 10:
            errors += 1
            continue
        
        try:
            vec = embed_batch([embed_text])[0]
        except Exception as e:
            errors += 1
            continue
        
        doc_id = str(i)
        meta = {
            'title': str(doc.get('title', ''))[:500],
            'authors': str(doc.get('authors', ''))[:300],
            'year': str(doc.get('year', '')),
            'journal': str(doc.get('journal', ''))[:200],
            'doi': str(doc.get('doi', ''))[:100],
            'domain_tags': str(doc.get('domain_tags', '')),
            'abstract': str(doc.get('abstract', ''))[:1000],
            'pdf_path': doc.get('path', ''),
            'hash': doc.get('hash', ''),
        }
        
        batch_ids.append(doc_id)
        batch_embeddings.append(vec)
        batch_metadatas.append(meta)
        
        # Flush in batches of 100
        if len(batch_ids) >= 100:
            col.add(ids=batch_ids, embeddings=batch_embeddings, metadatas=batch_metadatas)
            batch_ids, batch_embeddings, batch_metadatas = [], [], []
            if (i + 1) % 500 == 0:
                rate = (i + 1) / (time.time() - t0)
                print(f"    ... {i+1}/{len(manifest)} ({rate:.0f} papers/s)")
    
    # Flush remaining
    if batch_ids:
        col.add(ids=batch_ids, embeddings=batch_embeddings, metadatas=batch_metadatas)
    
    elapsed = time.time() - t0
    print(f"  Papers done: {col.count()} vectors in {elapsed:.1f}s ({errors} errors)")


def extract_text(pdf_path):
    """Extract text from PDF using PyMuPDF."""
    if fitz is None:
        return ""
    try:
        doc = fitz.open(pdf_path)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        return text
    except Exception:
        return ""


def chunk_text(text, chunk_size=None, overlap=None):
    """Split text into overlapping chunks."""
    if chunk_size is None:
        chunk_size = config.CHUNK_SIZE
    if overlap is None:
        overlap = config.CHUNK_OVERLAP
    
    # Clean the text
    text = text.strip()
    if len(text) < 50:
        return []
    
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if len(chunk) >= 50:  # Minimum chunk size
            chunks.append(chunk)
        start = end - overlap
    
    return chunks


def build_chunks(manifest=None, rebuild=False):
    """Embed chunk-level: paragraph-level vectors from full PDF text."""
    if fitz is None:
        print("  ERROR: PyMuPDF required. Install: pip install pymupdf")
        return
    
    if manifest is None:
        manifest = load_manifest()
    
    client = chromadb.PersistentClient(path=config.CHROMA_PATH)
    
    if rebuild:
        try:
            client.delete_collection(config.CHUNKS_COLLECTION)
        except:
            pass
    
    col = client.get_or_create_collection(
        name=config.CHUNKS_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    
    existing = col.count()
    if existing > 0 and not rebuild:
        print(f"  Chunks collection already has {existing:,} entries. Use --rebuild to wipe.")
        return
    
    print(f"  Processing {len(manifest)} documents for chunk embedding...")
    t0 = time.time()
    
    total_chunks = 0
    docs_processed = 0
    docs_failed = 0
    
    for i, doc in enumerate(manifest):
        pdf_path = doc.get('path', '')
        if not os.path.exists(pdf_path):
            docs_failed += 1
            continue
        
        # Extract text
        text = extract_text(pdf_path)
        if not text or len(text) < 100:
            docs_failed += 1
            continue
        
        # Chunk
        chunks = chunk_text(text)
        if not chunks:
            docs_failed += 1
            continue
        
        # Embed and store chunks
        title = doc.get('title', os.path.basename(pdf_path))
        
        batch_ids = []
        batch_embeddings = []
        batch_metadatas = []
        batch_documents = []
        
        for ci, chunk in enumerate(chunks):
            try:
                vec = embed_batch([chunk])[0]
            except Exception:
                continue
            
            chunk_id = f"{doc.get('hash', str(i))}_{ci}"
            meta = {
                'title': str(title)[:500],
                'year': str(doc.get('year', '')),
                'domain_tags': str(doc.get('domain_tags', '')),
                'chunk_index': ci,
                'total_chunks': len(chunks),
                'pdf_path': pdf_path,
                'chunk_preview': chunk[:150],
            }
            
            batch_ids.append(chunk_id)
            batch_embeddings.append(vec)
            batch_metadatas.append(meta)
            batch_documents.append(chunk)
            
            # Flush in batches of 50
            if len(batch_ids) >= 50:
                col.add(
                    ids=batch_ids,
                    embeddings=batch_embeddings,
                    metadatas=batch_metadatas,
                    documents=batch_documents,
                )
                total_chunks += len(batch_ids)
                batch_ids, batch_embeddings, batch_metadatas, batch_documents = [], [], [], []
        
        # Flush remaining chunks for this document
        if batch_ids:
            col.add(
                ids=batch_ids,
                embeddings=batch_embeddings,
                metadatas=batch_metadatas,
                documents=batch_documents,
            )
            total_chunks += len(batch_ids)
        
        docs_processed += 1
        
        if (i + 1) % 50 == 0:
            elapsed = time.time() - t0
            rate = docs_processed / elapsed if elapsed > 0 else 0
            eta = (len(manifest) - i) / rate / 3600 if rate > 0 else 0
            print(f"    ... {i+1}/{len(manifest)} docs | {total_chunks:,} chunks | {rate:.1f} docs/s | ETA: {eta:.1f}h")
    
    elapsed = time.time() - t0
    print(f"\n  Chunks done: {total_chunks:,} vectors from {docs_processed} docs in {elapsed:.0f}s")
    print(f"  Failed/skipped: {docs_failed} docs")
    print(f"  Collection size: {col.count():,}")


if __name__ == '__main__':
    args = sys.argv[1:]
    
    rebuild = '--rebuild' in args
    
    if '--papers' in args or '--all' in args or rebuild:
        build_papers(rebuild=rebuild)
    
    if '--chunks' in args or '--all' in args or rebuild:
        build_chunks(rebuild=rebuild)
    
    if not args:
        print("Usage:")
        print("  python -m jarvis.embedder --papers    # paper-level (~2 min)")
        print("  python -m jarvis.embedder --chunks    # chunk-level (~12 hrs)")
        print("  python -m jarvis.embedder --all       # both")
        print("  python -m jarvis.embedder --rebuild   # wipe + rebuild all")

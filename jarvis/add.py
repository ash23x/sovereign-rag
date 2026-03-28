"""
JARVIS V2 — Add Paper
Ingest a single PDF into both collections.

Usage:
    python -m jarvis.add "D:\new_papers\FBAR_packaging.pdf" --title "FBAR Microcap" --year 2005 --authors "Lin et al."
    python -m jarvis.add "D:\new_papers\FBAR_packaging.pdf"    # auto-extract metadata from PDF
"""
import os, sys, json, hashlib, time, argparse

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    import fitz
except ImportError:
    fitz = None

from jarvis.config import config
from jarvis.embedder import embed_batch, chunk_text, extract_text


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def add_paper(pdf_path, title=None, authors=None, year=None, doi=None, tags=None):
    """Add a single PDF to both collections + manifest."""
    import chromadb
    
    if not os.path.exists(pdf_path):
        print(f"  File not found: {pdf_path}")
        return False
    
    fhash = md5_file(pdf_path)
    fsize = os.path.getsize(pdf_path)
    fname = os.path.basename(pdf_path)
    
    # Auto-extract metadata from PDF if not provided
    if fitz and not title:
        try:
            doc = fitz.open(pdf_path)
            meta = doc.metadata
            if meta.get('title'):
                title = meta['title']
            if meta.get('author') and not authors:
                authors = meta['author']
            doc.close()
        except:
            pass
    
    if not title:
        title = os.path.splitext(fname)[0].replace('_', ' ').replace('-', ' ')
    if not authors:
        authors = ''
    if not year:
        year = ''
    if not tags:
        tags = 'user-added'
    
    print(f"  Adding: {title}")
    print(f"  File:   {pdf_path}")
    print(f"  Hash:   {fhash[:12]}...")
    
    client = chromadb.PersistentClient(path=config.CHROMA_PATH)
    
    # 1. Add to papers collection
    papers_col = client.get_or_create_collection(
        name=config.PAPERS_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    
    # Check for duplicate
    existing = papers_col.get(where={"hash": fhash}, include=[])
    if existing and existing['ids']:
        print(f"  [SKIP] Already in corpus (hash match)")
        return False
    
    embed_text = f"Title: {title}\nAuthors: {authors}\nYear: {year}\nTags: {tags}"
    vec = embed_batch([embed_text])[0]
    
    doc_id = f"add_{fhash[:16]}"
    papers_col.add(
        ids=[doc_id],
        embeddings=[vec],
        metadatas=[{
            'title': title, 'authors': authors, 'year': year,
            'doi': doi or '', 'domain_tags': tags,
            'pdf_path': pdf_path, 'hash': fhash,
            'abstract': '',
        }],
    )
    print(f"  Paper vector added.")
    
    # 2. Extract text and add chunks
    text = extract_text(pdf_path)
    if text and len(text) > 100:
        chunks = chunk_text(text)
        chunks_col = client.get_or_create_collection(
            name=config.CHUNKS_COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )
        
        added = 0
        for ci, chunk in enumerate(chunks):
            try:
                cvec = embed_batch([chunk])[0]
                chunks_col.add(
                    ids=[f"{fhash}_{ci}"],
                    embeddings=[cvec],
                    metadatas=[{
                        'title': title, 'year': year,
                        'domain_tags': tags,
                        'chunk_index': ci, 'total_chunks': len(chunks),
                        'pdf_path': pdf_path, 'chunk_preview': chunk[:150],
                    }],
                    documents=[chunk],
                )
                added += 1
            except:
                pass
        
        print(f"  {added} chunk vectors added.")
    else:
        print(f"  [WARN] No extractable text — paper-level only.")
    
    # 3. Update manifest
    if os.path.exists(config.MANIFEST_PATH):
        with open(config.MANIFEST_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['documents'].append({
            'hash': fhash, 'path': pdf_path, 'filename': fname,
            'size': fsize, 'copies': 1,
            'title': title, 'authors': authors, 'year': year,
            'doi': doi or '', 'abstract': '', 'domain_tags': [tags],
        })
        with open(config.MANIFEST_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"  Manifest updated.")
    
    print(f"  Done.")
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='JARVIS V2 — Add Paper')
    parser.add_argument('pdf', help='Path to PDF file')
    parser.add_argument('--title', default=None)
    parser.add_argument('--authors', default=None)
    parser.add_argument('--year', default=None)
    parser.add_argument('--doi', default=None)
    parser.add_argument('--tags', default=None)
    args = parser.parse_args()
    
    add_paper(args.pdf, title=args.title, authors=args.authors,
              year=args.year, doi=args.doi, tags=args.tags)

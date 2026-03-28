"""
JARVIS V2 — Corpus Crawler
Walks PDF roots, MD5-hashes every PDF, deduplicates, builds manifest.
The manifest is the single source of truth for what Jarvis indexes.

Usage:
    python -m jarvis.crawler                    # build manifest
    python -m jarvis.crawler --stats            # show manifest stats
"""
import os, sys, json, hashlib, time
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from jarvis.config import config


def md5_file(path, chunk_size=65536):
    """Fast MD5 of file contents."""
    h = hashlib.md5()
    try:
        with open(path, 'rb') as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, OSError):
        return None


def crawl(roots=None, exclude_dirs=None):
    """Walk all roots, hash every PDF, return deduplicated list."""
    if roots is None:
        roots = config.PDF_ROOTS
    if exclude_dirs is None:
        exclude_dirs = config.EXCLUDE_DIRS
    
    ZERO_HASH = 'd41d8cd98f00b204e9800998ecf8427e'
    hashes = defaultdict(list)
    total = 0
    errors = 0
    
    for root in roots:
        if not os.path.exists(root):
            print(f"  [SKIP] {root} not found")
            continue
        print(f"  Scanning: {root}")
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in exclude_dirs]
            for fname in filenames:
                if not fname.lower().endswith('.pdf'):
                    continue
                fpath = os.path.join(dirpath, fname)
                total += 1
                if total % 1000 == 0:
                    print(f"    ... {total} PDFs hashed")
                try:
                    fsize = os.path.getsize(fpath)
                except OSError:
                    errors += 1
                    continue
                fhash = md5_file(fpath)
                if fhash and fhash != ZERO_HASH and fsize > 0:
                    hashes[fhash].append({
                        'path': fpath,
                        'name': fname,
                        'size': fsize,
                    })
                else:
                    errors += 1
    
    # Deduplicate: keep one canonical path per unique hash
    # Prefer Lib4070 paths (structured vault) over BookLib paths
    manifest = []
    for fhash, copies in hashes.items():
        lib4070 = [c for c in copies if 'Lib4070' in c['path']]
        if lib4070:
            keeper = lib4070[0]
        else:
            keeper = copies[0]
        
        manifest.append({
            'hash': fhash,
            'path': keeper['path'],
            'filename': keeper['name'],
            'size': keeper['size'],
            'copies': len(copies),
        })
    
    stats = {
        'total_pdfs_scanned': total,
        'unique_documents': len(manifest),
        'duplicates_skipped': total - len(manifest) - errors,
        'errors': errors,
    }
    
    return manifest, stats


def enrich_from_old_index(manifest, old_index_path=None):
    """Pull metadata from the v1 master index where available."""
    if old_index_path is None:
        old_index_path = config.INDEX_PATH
    
    if not os.path.exists(old_index_path):
        print(f"  [SKIP] Old index not found: {old_index_path}")
        return manifest
    
    with open(old_index_path, 'r', encoding='utf-8') as f:
        old_idx = json.load(f)
    
    # Build lookup by filename (best we can do without hashing old index)
    fname_lookup = {}
    for entry in old_idx:
        files = entry.get('files', [])
        if isinstance(files, str):
            files = [files]
        for fp in files:
            fname = os.path.basename(fp.replace('/', os.sep))
            if fname:
                fname_lookup[fname.lower()] = entry
    
    enriched = 0
    for item in manifest:
        fname = item['filename'].lower()
        if fname in fname_lookup:
            old = fname_lookup[fname]
            item['title'] = old.get('title', '')
            item['authors'] = old.get('author', '')
            item['year'] = old.get('year', '')
            item['journal'] = old.get('journal', '')
            item['doi'] = old.get('doi', '')
            item['abstract'] = old.get('abstract', '')
            item['domain_tags'] = old.get('domain_tags', [])
            enriched += 1
        else:
            # Use filename as title placeholder
            clean_name = os.path.splitext(item['filename'])[0]
            clean_name = clean_name.replace('_', ' ').replace('-', ' ')
            item['title'] = clean_name
            item['authors'] = ''
            item['year'] = ''
            item['journal'] = ''
            item['doi'] = ''
            item['abstract'] = ''
            item['domain_tags'] = ['needs-metadata']
    
    print(f"  Enriched {enriched}/{len(manifest)} entries from v1 index")
    return manifest


def build_manifest():
    """Full pipeline: crawl, dedup, enrich, save."""
    print("=" * 60)
    print("  JARVIS V2 — MANIFEST BUILDER")
    print("=" * 60)
    
    t0 = time.time()
    manifest, stats = crawl()
    elapsed_crawl = time.time() - t0
    
    print(f"\n  Crawl complete in {elapsed_crawl:.1f}s")
    print(f"  Total PDFs:     {stats['total_pdfs_scanned']:,}")
    print(f"  Unique docs:    {stats['unique_documents']:,}")
    print(f"  Dupes skipped:  {stats['duplicates_skipped']:,}")
    print(f"  Errors:         {stats['errors']}")
    
    print(f"\n  Enriching from v1 index...")
    manifest = enrich_from_old_index(manifest)
    
    # Sort by title for readability
    manifest.sort(key=lambda x: x.get('title', '').lower())
    
    # Save
    output = {
        'version': 2,
        'created': time.strftime('%Y-%m-%d %H:%M:%S'),
        'stats': stats,
        'documents': manifest,
    }
    
    os.makedirs(os.path.dirname(config.MANIFEST_PATH), exist_ok=True)
    with open(config.MANIFEST_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    print(f"\n  Manifest saved: {config.MANIFEST_PATH}")
    print(f"  {len(manifest)} documents ready for embedding")
    print("=" * 60)
    
    return manifest


def show_stats():
    """Show manifest statistics."""
    if not os.path.exists(config.MANIFEST_PATH):
        print("No manifest found. Run crawler first.")
        return
    with open(config.MANIFEST_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    docs = data['documents']
    has_title = sum(1 for d in docs if d.get('title') and not d['title'].startswith('<'))
    has_abstract = sum(1 for d in docs if len(d.get('abstract', '')) > 50)
    has_doi = sum(1 for d in docs if d.get('doi'))
    has_meta = sum(1 for d in docs if 'needs-metadata' not in str(d.get('domain_tags', '')))
    
    print(f"\n  JARVIS V2 MANIFEST — {data['created']}")
    print(f"  Documents:     {len(docs):,}")
    print(f"  With title:    {has_title:,} ({100*has_title//len(docs)}%)")
    print(f"  With abstract: {has_abstract:,} ({100*has_abstract//len(docs)}%)")
    print(f"  With DOI:      {has_doi:,} ({100*has_doi//len(docs)}%)")
    print(f"  With metadata: {has_meta:,} ({100*has_meta//len(docs)}%)")


if __name__ == '__main__':
    if '--stats' in sys.argv:
        show_stats()
    else:
        build_manifest()

"""
JARVIS V2 — CLI / REPL
Interactive search interface.

Usage:
    python -m jarvis.cli "FBAR mass sensitivity"
    python -m jarvis.cli --interactive
    python -m jarvis.cli --stats
"""
import os, sys, argparse, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from jarvis.search import search, stats as get_stats
from jarvis.config import config


def fmt_paper(r, show_abs=False):
    """Format a single paper result."""
    lines = [f"\n{'~'*70}"]
    match_tag = " [KW]" if r.get('match_type') == 'keyword' else ""
    lines.append(f"  [{r['similarity']:.3f}]{match_tag}  {r['title']}")
    
    meta = []
    if r.get('year') and r['year'] != '?':
        meta.append(r['year'])
    if r.get('journal'):
        meta.append(r['journal'][:50])
    if r.get('authors'):
        auth = r['authors'].split(',')[0].split('\r')[0].strip()
        if ',' in r['authors'] or '\r' in r['authors']:
            auth += ' et al.'
        meta.append(auth)
    if meta:
        lines.append(f"  {' | '.join(meta)}")
    if r.get('tags'):
        lines.append(f"  Tags: {r['tags']}")
    if r.get('doi'):
        lines.append(f"  DOI: {r['doi']}")
    if r.get('pdf_path'):
        lines.append(f"  PDF: {r['pdf_path']}")
    if show_abs and r.get('abstract'):
        lines.append(f"  Abstract: {r['abstract'][:300]}...")
    return '\n'.join(lines)


def fmt_chunk(r):
    """Format a single chunk result."""
    lines = [f"\n{'~'*70}"]
    lines.append(f"  [{r['similarity']:.3f}]  {r['title']}")
    lines.append(f"  Chunk {r['chunk_index']}/{r['total_chunks']} | {r.get('year', '?')}")
    if r.get('text'):
        preview = r['text'][:200].replace('\n', ' ')
        lines.append(f"  >> {preview}")
    return '\n'.join(lines)


def run_search(query, n=5, mode='both', show_abs=False):
    """Execute search and print results."""
    result = search(query, n=n, mode=mode)
    
    if result['papers']:
        print(f"\n  Papers ({len(result['papers'])} results, {result['elapsed']}s)")
        for r in result['papers']:
            print(fmt_paper(r, show_abs=show_abs))
    elif mode in ('both', 'papers'):
        print(f"\n  No papers above {config.MIN_SIMILARITY} similarity threshold.")
    
    if result['chunks']:
        print(f"\n  Chunks ({len(result['chunks'])} results)")
        for r in result['chunks']:
            print(fmt_chunk(r))
    elif mode in ('both', 'chunks'):
        print(f"\n  No chunks above {config.MIN_SIMILARITY} similarity threshold.")
    
    print(f"\n{'~'*70}")


def show_stats():
    """Print corpus stats."""
    s = get_stats()
    print(f"\n{'='*50}")
    print(f"  JARVIS V2 CORPUS STATS")
    print(f"{'='*50}")
    print(f"  Paper vectors:   {s['paper_vectors']:,}")
    print(f"  Chunk vectors:   {s['chunk_vectors']:,}")
    print(f"  Manifest docs:   {s['manifest_docs']:,}")
    print(f"  Embed model:     {s['embed_model']}")
    print(f"  Min similarity:  {s['min_similarity']}")
    print(f"{'='*50}\n")


def interactive():
    """REPL mode."""
    show_stats()
    print("  Commands:")
    print("    <query>          Search papers + chunks")
    print("    /p <query>       Papers only")
    print("    /c <query>       Chunks only")
    print("    /abs <query>     Search with abstracts")
    print("    /open <query>    Open top PDF")
    print("    /n <num>         Set results count")
    print("    /stats           Corpus stats")
    print("    /q               Quit")
    print()
    
    n = config.DEFAULT_RESULTS
    
    while True:
        try:
            q = input("jarvis> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        
        if not q:
            continue
        if q.lower() in ('/q', '/quit', 'quit', 'exit'):
            print("Bye.")
            break
        elif q.lower() == '/stats':
            show_stats()
        elif q.lower().startswith('/n '):
            try:
                n = int(q.split()[1])
                print(f"  Results set to {n}")
            except:
                print("  Usage: /n <number>")
        elif q.lower().startswith('/abs '):
            run_search(q[5:], n=n, show_abs=True)
        elif q.lower().startswith('/p '):
            run_search(q[3:], n=n, mode='papers')
        elif q.lower().startswith('/c '):
            run_search(q[3:], n=n, mode='chunks')
        elif q.lower().startswith('/open '):
            result = search(q[6:], n=1, mode='papers')
            if result['papers'] and result['papers'][0].get('pdf_path'):
                path = result['papers'][0]['pdf_path']
                print(f"  Opening: {result['papers'][0]['title'][:70]}")
                os.startfile(path)
            else:
                print("  No PDF found.")
        else:
            run_search(q, n=n)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='JARVIS V2 — Search')
    parser.add_argument('query', nargs='*', help='Search query')
    parser.add_argument('--n', type=int, default=5)
    parser.add_argument('--abs', action='store_true')
    parser.add_argument('--interactive', '-i', action='store_true')
    parser.add_argument('--stats', action='store_true')
    args = parser.parse_args()
    
    if args.stats:
        show_stats()
    elif args.interactive:
        interactive()
    elif args.query:
        run_search(' '.join(args.query), n=args.n, show_abs=args.abs)
    else:
        interactive()

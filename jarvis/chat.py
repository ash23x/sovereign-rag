"""
JARVIS V2 — RAG Chat
Ask questions, get answers grounded in the research corpus.
Supports both local (Ollama) and cloud (Anthropic) synthesis.

Optimisation history:
  2026-03-24a: cloud bridge (Anthropic API)
  2026-03-24b: model-aware chunk count, enriched system prompt, query expansion

Usage:
    python -m jarvis.chat                              # local default
    python -m jarvis.chat --model claude-sonnet-4-6    # cloud
    python -m jarvis.chat --cloud                      # cloud (shortcut)
"""
import sys, json, re, requests

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from jarvis.search import search_papers, search_chunks, embed, expand_query
from jarvis.config import config
from jarvis.cloud_chat import cloud_ask, CLOUD_MODELS


# ─── System Prompt ────────────────────────────────────────────────────
# This is sent to both local and cloud models. Keep it tight — every
# token costs money on Claude, and eats context window on local models.
SYSTEM_PROMPT = """You are a research intelligence system built on a curated corpus of scientific papers and technical documents. Your knowledge comes from the source material provided to you in each query.

When answering:
- Ground every claim in the provided source excerpts. Cite by [Source N].
- If sources partially answer the question, say what they cover and what's missing.
- When sources span multiple domains, actively synthesise connections between them — that cross-domain bridging is your primary value.
- Be precise about technical claims. Distinguish between what the sources state and what you're inferring.
- Suggest specific follow-up queries or papers when relevant.
- Think like a researcher, not a search engine."""


# ─── Model-Aware Retrieval Config ─────────────────────────────────────
# Cloud models have huge context windows — feed them more chunks for
# better cross-domain coverage. Local models are context-starved.
def _retrieval_config(model):
    """Return (n_chunks, n_papers) tuned for the model's capacity."""
    if not model:
        return 5, 3
    m = model.lower()
    if 'opus' in m:
        return 15, 5     # Opus: max quality, max context, worth the cost
    if 'sonnet' in m or 'claude' in m:
        return 12, 5     # Sonnet: still 200K context, nearly as good
    if '30b' in m or 'moe' in m:
        return 7, 4      # Qwen3 MoE: 4K-8K context, moderate
    return 5, 3           # Everything else: conservative


def is_cloud_model(model_name):
    return model_name and model_name.startswith('claude-')


def parse_thinking(text):
    """Extract <think>...</think> blocks from local model output."""
    pattern = r'<think>(.*?)</think>'
    match = re.search(pattern, text, re.DOTALL)
    if match:
        thinking = match.group(1).strip()
        answer = re.sub(pattern, '', text, flags=re.DOTALL).strip()
        return thinking, answer
    return '', text.strip()


def ask(question, model=None, n_chunks=None, n_papers=None, temperature=None, num_predict=None, num_ctx=None):
    """Ask a question. Jarvis finds sources, LLM synthesises answer.
    
    Chunk/paper counts auto-tune to the model if not explicitly set.
    Cloud models get more chunks (bigger context window = better cross-domain).
    """
    if model is None:
        model = config.CHAT_MODEL

    # Auto-tune retrieval to model capacity
    default_chunks, default_papers = _retrieval_config(model)
    if n_chunks is None:
        n_chunks = default_chunks
    if n_papers is None:
        n_papers = default_papers

    print(f"\n  Searching corpus ({n_chunks} chunks, {n_papers} papers)...")
    
    # Use expanded query for search (acronym-aware)
    chunks = search_chunks(question, n=n_chunks, min_sim=0.50)
    papers = search_papers(question, n=n_papers, min_sim=0.50)

    if not chunks and not papers:
        print("  Jarvis has no relevant sources for this query.")
        return None

    # Build context
    context_parts = []
    for i, c in enumerate(chunks):
        context_parts.append(f"[Source {i+1}: {c['title']}]\n{c['text']}\n")
    context = "\n---\n".join(context_parts)
    paper_list = "\n".join(
        f"  - {p['title']} ({p['year']})" for p in papers
    )

    # ══════════════════════════════════════════════════
    # ROUTE: Cloud (Anthropic) or Local (Ollama)
    # ══════════════════════════════════════════════════
    if is_cloud_model(model):
        print(f"  Thinking ({model} via Anthropic, {n_chunks} sources)...\n")
        result = cloud_ask(
            question=question,
            system_prompt=SYSTEM_PROMPT,
            context=context,
            paper_list=paper_list,
            model=model,
        )
        answer = result.get('answer', '')
        thinking = result.get('thinking', '')
        usage = result.get('usage', {})
        if usage:
            # Accurate cost calc per model
            if 'opus' in model:
                cost_in = usage.get('input_tokens', 0) * 0.015 / 1000
                cost_out = usage.get('output_tokens', 0) * 0.075 / 1000
            else:
                cost_in = usage.get('input_tokens', 0) * 0.003 / 1000
                cost_out = usage.get('output_tokens', 0) * 0.015 / 1000
            total_cost = cost_in + cost_out
            print(f"  [Cloud: {usage.get('input_tokens',0)} in / {usage.get('output_tokens',0)} out = ${total_cost:.3f}]")

    else:
        # LOCAL: Ollama path
        prompt = f"""QUESTION: {question}

RELEVANT EXCERPTS FROM CORPUS:
{context}

RELATED PAPERS IN CORPUS:
{paper_list}

Provide a clear, direct answer grounded in these sources. Cite source numbers."""

        print(f"  Thinking ({model} via Ollama, {n_chunks} sources)...\n")

        try:
            resp = requests.post(
                f"{config.OLLAMA_URL}/api/generate",
                json={
                    "model": model,
                    "system": SYSTEM_PROMPT,
                    "prompt": prompt,
                    "stream": False,
                    "keep_alive": 0,
                    "options": {
                        "num_ctx": num_ctx or 4096,
                        **({"temperature": temperature} if temperature is not None else {}),
                        **({"num_predict": num_predict} if num_predict is not None else {}),
                    },
                },
                timeout=180,
            )
            resp.raise_for_status()
            raw_answer = resp.json().get("response", "").strip()
        except requests.exceptions.Timeout:
            raw_answer = "[Request timed out — try a shorter question.]"
        except Exception as e:
            print(f"  Ollama error: {e}")
            raw_answer = f"[Ollama error: {e}]"

        if not raw_answer:
            raw_answer = "[No response generated — the model may be unavailable.]"

        thinking, answer = parse_thinking(raw_answer)

    # Print preview
    print(f"  {answer[:200]}...\n" if len(answer) > 200 else f"  {answer}\n")

    result_dict = {
        'answer': answer,
        'thinking': thinking,
        'sources_chunks': [
            {'title': c['title'], 'similarity': c['similarity'], 'pdf_path': c.get('pdf_path', '')}
            for c in chunks
        ],
        'sources_papers': [
            {'title': p['title'], 'year': p.get('year'), 'similarity': p['similarity'], 'pdf_path': p.get('pdf_path', '')}
            for p in papers
        ],
        'model': model,
    }
    if is_cloud_model(model):
        try:
            result_dict['usage'] = usage
        except NameError:
            pass
    return result_dict


def interactive(model=None):
    """Chat REPL."""
    if model is None:
        model = config.CHAT_MODEL

    cloud_tag = " [CLOUD]" if is_cloud_model(model) else " [LOCAL]"
    print(f"\n{'='*50}")
    print(f"  JARVIS V2 Chat — {model}{cloud_tag}")
    print(f"  /q to quit | /sources for last sources")
    print(f"  /cloud    → switch to Claude Sonnet")
    print(f"  /opus     → switch to Claude Opus")
    print(f"  /local    → switch to local Ollama")
    print(f"{'='*50}\n")
    last_result = None
    while True:
        try:
            q = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break
        if not q:
            continue
        if q.lower() in ('/q', 'quit', 'exit'):
            break
        if q.lower() == '/sources' and last_result:
            for s in last_result.get('sources_papers', []):
                print(f"  [{s['similarity']:.3f}] {s['title']} ({s.get('year','?')})")
            continue
        if q.lower() == '/cloud':
            model = config.CLOUD_DEFAULT_MODEL
            print(f"  Switched to {model} [CLOUD]")
            continue
        if q.lower() == '/opus':
            model = 'claude-opus-4-6'
            print(f"  Switched to {model} [CLOUD]")
            continue
        if q.lower() == '/local':
            model = config.CHAT_MODEL
            print(f"  Switched to {model} [LOCAL]")
            continue
        last_result = ask(q, model=model)


if __name__ == '__main__':
    model = config.CHAT_MODEL
    for i, arg in enumerate(sys.argv):
        if arg == '--model' and i + 1 < len(sys.argv):
            model = sys.argv[i + 1]
        if arg == '--cloud':
            model = config.CLOUD_DEFAULT_MODEL
        if arg == '--opus':
            model = 'claude-opus-4-6'
    interactive(model=model)

"""
JARVIS V2 — Cloud Chat Bridge (Anthropic API)
Drop-in replacement for Ollama synthesis layer.
Same prompt format, same response structure, vastly superior reasoning.

Requires: JARVIS_ANTHROPIC_KEY env var (or .env file)
Usage: Triggered automatically when model name starts with "claude-"
"""
import os, requests, json


# API config
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


def get_api_key():
    """Get Anthropic API key from env var."""
    key = os.environ.get("JARVIS_ANTHROPIC_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        # Try .env file in JarvisV2 root
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env')
        if os.path.exists(env_path):
            with open(env_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('JARVIS_ANTHROPIC_KEY=') or line.startswith('ANTHROPIC_API_KEY='):
                        key = line.split('=', 1)[1].strip().strip('"').strip("'")
                        break
    return key


def cloud_ask(question, system_prompt, context, paper_list, model="claude-sonnet-4-6",
              max_tokens=2048):
    """
    Send a RAG query to the Anthropic API.
    
    Same inputs as the Ollama path in chat.py — system prompt, retrieved
    context chunks, paper list, and the user's question.
    
    Returns: dict with 'answer', 'thinking', 'model' keys
             (same shape as Ollama response for drop-in compatibility)
    """
    api_key = get_api_key()
    if not api_key:
        return {
            'answer': '[ERROR] No Anthropic API key found. Set JARVIS_ANTHROPIC_KEY env var or add to D:\\JarvisV2\\.env',
            'thinking': '',
            'model': model,
        }

    # Build the user message — same structure as Ollama prompt
    user_msg = f"""QUESTION: {question}

RELEVANT EXCERPTS FROM CORPUS:
{context}

RELATED PAPERS IN CORPUS:
{paper_list}

Provide a clear, direct answer grounded in these sources. Cite source numbers."""

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
    }

    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": [
            {"role": "user", "content": user_msg}
        ],
    }

    try:
        resp = requests.post(ANTHROPIC_URL, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()

        # Extract text from response content blocks
        answer_parts = []
        for block in data.get('content', []):
            if block.get('type') == 'text':
                answer_parts.append(block['text'])

        answer = '\n'.join(answer_parts).strip()

        # Usage stats for cost awareness
        usage = data.get('usage', {})
        in_tokens = usage.get('input_tokens', 0)
        out_tokens = usage.get('output_tokens', 0)

        return {
            'answer': answer,
            'thinking': '',
            'model': model,
            'usage': {
                'input_tokens': in_tokens,
                'output_tokens': out_tokens,
            },
        }

    except requests.exceptions.HTTPError as e:
        error_body = ""
        try:
            error_body = e.response.json().get('error', {}).get('message', str(e))
        except Exception:
            error_body = str(e)
        return {
            'answer': f'[Anthropic API error: {error_body}]',
            'thinking': '',
            'model': model,
        }

    except requests.exceptions.Timeout:
        return {
            'answer': '[Anthropic API timeout — try a shorter question or check your connection.]',
            'thinking': '',
            'model': model,
        }

    except Exception as e:
        return {
            'answer': f'[Cloud chat error: {e}]',
            'thinking': '',
            'model': model,
        }


# Available cloud models — shown in /models endpoint
CLOUD_MODELS = [
    {"name": "claude-sonnet-4-6", "label": "Claude Sonnet 4.6 (~$0.02/query)", "tier": "fast"},
    {"name": "claude-opus-4-6", "label": "Claude Opus 4.6 (~$0.08/query)", "tier": "max"},
]

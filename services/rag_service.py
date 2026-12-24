import math
import re
from collections import Counter
from models.models import db, KnowledgeDocument, KnowledgeChunk
from services.ai_service import ai_service

STOPWORDS = {
    'the', 'and', 'for', 'that', 'this', 'with', 'from', 'are', 'was', 'were',
    'have', 'has', 'had', 'not', 'but', 'all', 'can', 'will', 'must', 'your',
    'our', 'their', 'into', 'within', 'about', 'more', 'than', 'when', 'what',
    'which', 'who', 'how', 'why', 'any', 'also', 'may', 'such', 'been'
}


def _tokenize(text: str):
    tokens = re.findall(r"[a-zA-Z0-9_]+", (text or "").lower())
    return [t for t in tokens if len(t) > 2 and t not in STOPWORDS]


def chunk_text(text: str, max_words: int = 120) -> list:
    """Splits document text into semantically coherent chunks for RAG indexing."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text or "") if p.strip()]
    chunks = []
    current = []
    current_len = 0

    for para in paragraphs:
        words = para.split()
        if current_len + len(words) <= max_words:
            current.append(para)
            current_len += len(words)
        else:
            if current:
                chunks.append(" ".join(current))
            # If single paragraph is very long, split by slice
            if len(words) > max_words:
                for i in range(0, len(words), max_words):
                    chunks.append(" ".join(words[i:i + max_words]))
                current = []
                current_len = 0
            else:
                current = [para]
                current_len = len(words)
    if current:
        chunks.append(" ".join(current))
    return chunks or ([text.strip()] if text and text.strip() else [])


def ingest_document(title: str, content: str, department_code: str = "ALL",
                    category: str = "Policy", file_name: str = "",
                    source_type: str = "text", uploaded_by: str = "Admin") -> KnowledgeDocument:
    """Stores and indexes a document into the enterprise RAG knowledge store."""
    doc = KnowledgeDocument(
        title=(title or "Untitled Document").strip()[:200],
        department_code=(department_code or "ALL").upper(),
        category=(category or "Policy").strip(),
        file_name=file_name or "",
        source_type=source_type,
        content=(content or "").strip(),
        status="Indexed",
        uploaded_by=uploaded_by
    )
    db.session.add(doc)
    db.session.flush()

    chunks = chunk_text(doc.content)
    for idx, ch in enumerate(chunks):
        toks = _tokenize(ch)
        kw = ",".join(sorted(set(toks))[:25])
        db.session.add(KnowledgeChunk(
            document_id=doc.id,
            chunk_index=idx,
            content=ch,
            keywords=kw,
            token_count=max(1, int(len(ch.split()) * 1.3))
        ))
    doc.chunk_count = len(chunks)
    db.session.commit()
    return doc


def retrieve_relevant_chunks(query: str, department_code: str = None, top_k: int = 4) -> list:
    """
    Hybrid TF-IDF / Cosine Similarity + keyword boost retrieval over KnowledgeChunk.
    Returns ranked list of chunks with source attribution and normalized scores.
    """
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    chunk_query = KnowledgeChunk.query.join(KnowledgeDocument)
    if department_code and department_code.upper() not in ("ALL", "ADMIN", "COMPLIANCE"):
        chunk_query = chunk_query.filter(
            KnowledgeDocument.department_code.in_([department_code.upper(), "ALL", "COMPLIANCE"])
        )
    chunks = chunk_query.all()
    if not chunks:
        return []

    # Build IDF
    doc_freq = Counter()
    chunk_toks = []
    for ch in chunks:
        toks = _tokenize(ch.content + " " + (ch.document.title if ch.document else ""))
        chunk_toks.append(toks)
        for t in set(toks):
            doc_freq[t] += 1

    n_docs = len(chunks)
    q_counts = Counter(q_tokens)
    q_vec = {t: c * (math.log((n_docs + 1) / (doc_freq.get(t, 0) + 1)) + 1.0) for t, c in q_counts.items()}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scored = []
    for ch, toks in zip(chunks, chunk_toks):
        if not toks:
            continue
        t_counts = Counter(toks)
        dot = 0.0
        d_norm_sq = 0.0
        for t, c in t_counts.items():
            idf = math.log((n_docs + 1) / (doc_freq.get(t, 0) + 1)) + 1.0
            w = c * idf
            d_norm_sq += w * w
            if t in q_vec:
                dot += w * q_vec[t]
        d_norm = math.sqrt(d_norm_sq) or 1.0
        sim = dot / (q_norm * d_norm)

        # Small title overlap boost
        title_toks = set(_tokenize(ch.document.title if ch.document else ""))
        overlap = len(set(q_tokens) & title_toks)
        score = min(0.99, round(sim + (0.08 * overlap), 3))

        if score > 0.05:
            scored.append({
                "chunk_id": ch.id,
                "document_id": ch.document_id,
                "title": ch.document.title if ch.document else "Unknown",
                "category": ch.document.category if ch.document else "Policy",
                "department_code": ch.document.department_code if ch.document else "ALL",
                "content": ch.content,
                "score": score
            })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def rag_answer(query: str, department_code: str = None, top_k: int = 3) -> dict:
    """Generates a grounded answer with explicit RAG source citations."""
    sources = retrieve_relevant_chunks(query, department_code=department_code, top_k=top_k)
    if not sources:
        return {
            "answer": "No matching documents were found in the enterprise knowledge store. Upload relevant policies or SOPs to enable grounded RAG answers.",
            "sources": [],
            "confidence": 40,
            "mode": "rag-empty"
        }

    context_block = "\n\n".join(
        f"[Source {i+1}: {s['title']} ({s['department_code']})]\n{s['content']}"
        for i, s in enumerate(sources)
    )

    # Attempt Gemini if configured
    if ai_service.api_key:
        prompt = (
            f"Answer the user question strictly using the verified enterprise sources below. "
            f"Cite sources inline as [Source 1], [Source 2].\n\n"
            f"SOURCES:\n{context_block}\n\nQUESTION: {query}"
        )
        llm_resp = ai_service.call_gemini(prompt, json_format=False, temperature=0.1)
        if llm_resp:
            avg_score = sum(s["score"] for s in sources) / len(sources)
            return {
                "answer": llm_resp.strip(),
                "sources": sources,
                "confidence": min(98, max(70, int(round(avg_score * 120)))),
                "mode": "gemini-rag"
            }

    # Resilient grounded synthesis fallback
    best = sources[0]
    bullet_lines = [f"• **{s['title']}** (relevance {int(s['score']*100)}%): {s['content'][:220]}..." for s in sources]
    synthesized = (
        f"Based on {len(sources)} retrieved enterprise knowledge source(s), here is the grounded guidance for your query:\n\n"
        f"{best['content']}\n\n"
        f"**Supporting Citations:**\n" + "\n".join(bullet_lines)
    )
    avg_score = sum(s["score"] for s in sources) / len(sources)
    return {
        "answer": synthesized,
        "sources": sources,
        "confidence": min(95, max(68, int(round(avg_score * 115)))),
        "mode": "local-rag"
    }

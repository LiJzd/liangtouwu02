# -*- coding: utf-8 -*-
"""
PigBot DSH - Liangtouwu Knowledge RAG Atomic Tool
================================================
Tool: query_liangtouwu_knowledge (L0 Read-Only)
Retrieves authoritative Jinhua Liangtouwu breed characteristics, local feeding standards,
Gompertz inflection points, veterinary procedures, and genomics/acoustic datasets.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

from ..contracts import RiskLevel, SecurityContext, ToolContract

logger = logging.getLogger("pigbot_dsh.knowledge_tools")

# Which retrieval path produced the answer. Reported on every response so a
# keyword-ranked or stub-corpus answer is never mistaken for a semantic hit
# against the full library.
MODE_VECTOR = "vector"
MODE_KEYWORD = "keyword"
MODE_STUB = "stub_corpus"


class KnowledgeItem(BaseModel):
    """Retrieved Knowledge Chunk Item"""
    chunk_id: int = Field(..., description="切片索引编号")
    category: str = Field(..., description="知识类别，如品种特征、饲喂标准、科学数据集等")
    text: str = Field(..., description="知识切片详细文本内容")
    score: Optional[float] = Field(
        default=None,
        description="相似度得分或距离度量；检索器未提供时为 null（不得臆造置信度）",
    )

    model_config = ConfigDict(extra="ignore")


class QueryLiangtouwuKnowledgeInput(BaseModel):
    """Input schema for query_liangtouwu_knowledge"""
    query_text: str = Field(
        ...,
        min_length=2,
        description="技术员或养殖户的自然语言提问内容",
    )
    top_n: int = Field(
        default=3,
        ge=1,
        le=10,
        description="召回知识切片数，默认 3",
    )

    model_config = ConfigDict(extra="forbid")


class QueryLiangtouwuKnowledgeOutput(BaseModel):
    """Output schema for query_liangtouwu_knowledge"""
    results: List[KnowledgeItem] = Field(default_factory=list, description="检索命中的知识切片列表")
    total_hits: int = Field(..., ge=0, description="匹配到的知识条目总数")
    retrieval_mode: str = Field(
        default=MODE_VECTOR,
        description=(
            "检索路径：'vector' 语义向量检索；'keyword' 向量库不可用时的关键词降级检索；"
            "'stub_corpus' 知识库缺失时的极简兜底语料（回答不完整）。"
        ),
    )

    model_config = ConfigDict(extra="ignore")


async def handle_query_liangtouwu_knowledge(
    args: Dict[str, Any],
    context: Optional[SecurityContext] = None,
) -> Dict[str, Any]:
    """
    Handler implementation for query_liangtouwu_knowledge.
    First attempts vector database query via Chroma; falls back to deterministic chunk matching.
    """
    query_text = args.get("query_text", "").strip()
    top_n = int(args.get("top_n", 3))

    if not query_text:
        raise ValueError("Parameter 'query_text' must not be empty")

    results: List[Dict[str, Any]] = []
    retrieval_mode = MODE_VECTOR

    # 1. Try vector RAG query from pig_rag.liangtouwu_knowledge_rag
    try:
        from pig_rag.liangtouwu_knowledge_rag import query_liangtouwu_knowledge as rag_query
        rag_hits = rag_query(query_text=query_text, top_n=top_n)
        for hit in rag_hits:
            raw_score = hit.get("score")
            results.append({
                "chunk_id": int(hit.get("chunk_id", 0)),
                "category": str(hit.get("category", "两头乌专属知识")),
                "text": str(hit.get("text", "")),
                # A missing similarity score used to default to 0.85, inventing a
                # confidence the retriever never reported. None means "unknown".
                "score": float(raw_score) if raw_score is not None else None,
            })
    except Exception as e:
        # Was logger.debug, so a vector store that never came up looked identical
        # to one returning no hits.
        logger.warning(
            "[RAG][VECTOR-UNAVAILABLE] Falling back to keyword matching: %s: %s",
            type(e).__name__, e,
        )
        retrieval_mode = MODE_KEYWORD

    # 2. Keyword matching over the same corpus when vector search is unavailable
    #    or returns nothing.
    #
    #    Unlike the other read tools, this fallback is not fabricated data: it
    #    searches the real knowledge chunks, just with a weaker ranking. It stays
    #    enabled in live mode, but the response says which path answered so a
    #    keyword-ranked answer is not mistaken for a semantic match.
    if not results:
        if retrieval_mode == MODE_VECTOR:
            retrieval_mode = MODE_KEYWORD
        try:
            from pig_rag.liangtouwu_knowledge_rag import LIANGTOUWU_KNOWLEDGE_CHUNKS
            chunks = LIANGTOUWU_KNOWLEDGE_CHUNKS
        except ImportError:
            # Last-resort stub corpus: real domain text, but a fraction of the
            # library, so an answer drawn from it must be marked as such.
            logger.warning(
                "[RAG][STUB-CORPUS] Knowledge library unavailable; answering from "
                "a 3-chunk stub. Answers will be incomplete."
            )
            retrieval_mode = MODE_STUB
            chunks = [
                "【金华两头乌品种品系与体型特征介绍】I系寿字头、II系川字头、III系老鼠头，肌内脂肪IMF≥4.0%，适于金华火腿加工。",
                "【金华猪地方标准后备母猪饲养管理 DB3307/T 71—2018】5月龄开始强制限饲，6月龄体重严格控制在50kg左右，耐受粗纤维饲粮。",
                "【金华两头乌科研前沿与多模态数据集汇编】包含 JH-T2T 端粒到端粒基因组(NCBI PRJNA1238047)、TIRPigEar红外耳温与aSwine声学数据集。",
            ]

        # Rank chunks by simple keyword match relevance
        scored_chunks = []
        keywords = [k for k in query_text.replace("？", " ").replace("，", " ").split() if len(k) >= 1]
        for idx, text in enumerate(chunks):
            # Extract category tag
            title_start = text.find("【")
            title_end = text.find("】")
            category = "两头乌专属知识"
            if title_start != -1 and title_end != -1:
                category = text[title_start + 1 : title_end]

            # Count keyword hits
            hit_count = sum(1 for kw in keywords if kw in text)
            # Normalize score
            score = max(0.2, min(0.99, 0.5 + hit_count * 0.15))
            scored_chunks.append((hit_count, score, idx, category, text))

        scored_chunks.sort(key=lambda x: (x[0], x[1]), reverse=True)

        for _, score, idx, cat, txt in scored_chunks[:top_n]:
            results.append({
                "chunk_id": idx,
                "category": cat,
                "text": txt,
                "score": round(score, 4),
            })

    output_items = [
        KnowledgeItem(
            chunk_id=item["chunk_id"],
            category=item["category"],
            text=item["text"],
            score=item["score"],
        )
        for item in results
    ]

    return QueryLiangtouwuKnowledgeOutput(
        results=output_items,
        total_hits=len(output_items),
        retrieval_mode=retrieval_mode,
    ).model_dump()


query_liangtouwu_knowledge_contract = ToolContract(
    name="query_liangtouwu_knowledge",
    description="检索金华两头乌专属数字化知识库（基于 Chroma 向量库和精选切片），获取品种特性、标准规范、生长拐点、疫病规程与前沿组学数据集。",
    risk_level=RiskLevel.L0,
    input_model=QueryLiangtouwuKnowledgeInput,
    output_model=QueryLiangtouwuKnowledgeOutput,
    timeout_seconds=5.0,
    max_retries=1,
    retry_backoff_base=0.5,
    side_effects=False,
    is_deterministic=True,
    requires_approval=False,
)

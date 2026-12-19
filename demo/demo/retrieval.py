"""Chroma retrieval with live OpenAI embeddings and strict abstention."""

import os
from typing import Any

import chromadb
from openai import AsyncOpenAI

from .metrics import COST, TOKENS

THRESHOLD = float(os.getenv("RETRIEVAL_SIMILARITY_THRESHOLD", "0.18"))
COLLECTION = "support-knowledge"
DOCUMENTS = [
    ("refund-policy", "Refund Policy", "Customers can request a refund within 30 days of purchase. Refund requests must include the order ID. Approved refunds return to the original payment method within 5-7 business days."),
    ("billing-sla", "Billing Support SLA", "Billing queries receive an initial response within 24 business hours. Duplicate charges and failed payments are high priority."),
    ("pricing-tiers", "Pricing Tiers", "Basic costs $19 monthly for 1 user. Pro costs $49 monthly for 5 users. Enterprise pricing is custom."),
    ("ticket-escalation", "Ticket Escalation", "Customers can request escalation when an issue remains unresolved after the initial response. Account access and payment issues are urgent."),
]


async def retrieve(query: str, *, force_empty: bool = False) -> list[dict[str, Any]]:
    client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    collection = chromadb.PersistentClient(path=os.getenv("CHROMA_PATH", "/data/chroma")).get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    token_count = 0
    if collection.count() == 0:
        texts = [f"{title}: {body}" for _, title, body in DOCUMENTS]
        embedded = await client.embeddings.create(model="text-embedding-3-small", input=texts)
        vectors = embedded.data
        token_count += embedded.usage.prompt_tokens if embedded.usage else 0
        collection.add(ids=[d[0] for d in DOCUMENTS], documents=texts, embeddings=[v.embedding for v in vectors], metadatas=[{"title": d[1]} for d in DOCUMENTS])
    embedded_query = await client.embeddings.create(model="text-embedding-3-small", input=query)
    token_count += embedded_query.usage.prompt_tokens if embedded_query.usage else 0
    query_vector = embedded_query.data[0].embedding
    result = collection.query(query_embeddings=[query_vector], n_results=2, include=["documents", "metadatas", "distances"])
    docs = []
    for text, meta, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
        similarity = 1.0 - float(distance)
        if similarity >= THRESHOLD:
            docs.append({"title": meta["title"], "content": text, "similarity": similarity})
    if force_empty:
        docs = []
    if token_count:
        TOKENS.labels(type="input", model="text-embedding-3-small").inc(token_count)
        spend = token_count * 0.02 / 1_000_000
        if docs:
            COST.labels(model="text-embedding-3-small", kind="normal", waste_type="none").inc(spend)
        else:
            COST.labels(model="text-embedding-3-small", kind="waste", waste_type="bad_retrieval").inc(spend)
    return docs

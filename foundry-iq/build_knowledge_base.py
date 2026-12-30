"""Build the Foundry IQ (Azure AI Search) knowledge layer for the POC (idempotent, keyless).

* Index `enterprise-docs` (approved, internal documents) with vectors + semantic configuration
* Knowledge source `enterprise-docs-ks` and knowledge base `enterprise-kb` (exposes an MCP endpoint)
* Index `restricted-memos` holding a canary document that is deliberately NOT attached to any knowledge base

Usage: python foundry-iq/build_knowledge_base.py --search <name> --foundry <account-name>
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
API = "2026-10-01"
EMBED_DEPLOYMENT = "text-embedding-3-small"


def tok(resource):
    return subprocess.check_output(["az", "account", "get-access-token", "--resource", resource,
                                    "--query", "accessToken", "-o", "tsv"], text=True, shell=True).strip()


def parse_doc(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip().strip('"')
    return meta, m.group(2).strip()


def embed(foundry, texts):
    h = {"Authorization": f"Bearer {tok('https://cognitiveservices.azure.com')}"}
    r = requests.post(f"https://{foundry}.cognitiveservices.azure.com/openai/v1/embeddings", headers=h,
                      json={"model": EMBED_DEPLOYMENT, "input": texts})
    r.raise_for_status()
    return [d["embedding"] for d in r.json()["data"]]


def index_def(name, foundry):
    return {
        "name": name,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "doc_id", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "title", "type": "Edm.String", "searchable": True, "retrievable": True},
            {"name": "content", "type": "Edm.String", "searchable": True, "retrievable": True},
            {"name": "account_id", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "doc_type", "type": "Edm.String", "filterable": True, "retrievable": True, "facetable": True},
            {"name": "published", "type": "Edm.DateTimeOffset", "filterable": True, "sortable": True, "retrievable": True},
            {"name": "author_role", "type": "Edm.String", "retrievable": True},
            {"name": "sensitivity", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "source_uri", "type": "Edm.String", "retrievable": True},
            {"name": "content_vector", "type": "Collection(Edm.Single)", "searchable": True, "retrievable": False,
             "dimensions": 1536, "vectorSearchProfile": "vprofile"},
        ],
        "vectorSearch": {
            "algorithms": [{"name": "hnsw", "kind": "hnsw"}],
            "profiles": [{"name": "vprofile", "algorithm": "hnsw", "vectorizer": "aoai"}],
            "vectorizers": [{"name": "aoai", "kind": "azureOpenAI", "azureOpenAIParameters": {
                "resourceUri": f"https://{foundry}.openai.azure.com", "deploymentId": EMBED_DEPLOYMENT,
                "modelName": EMBED_DEPLOYMENT}}],
        },
        "semantic": {"defaultConfiguration": "semantic_config", "configurations": [{
            "name": "semantic_config", "prioritizedFields": {
                "titleField": {"fieldName": "title"},
                "prioritizedContentFields": [{"fieldName": "content"}],
                "prioritizedKeywordsFields": [{"fieldName": "doc_type"}, {"fieldName": "account_id"}]}}]},
    }


def put(url, body, h):
    r = requests.put(url, headers=h, json=body)
    if not r.ok:
        raise RuntimeError(f"PUT {url} -> {r.status_code} {r.text}")
    return r


def load(search, foundry, index, folder: Path, h):
    put(f"https://{search}.search.windows.net/indexes/{index}?api-version={API}", index_def(index, foundry), h)
    docs = [parse_doc(p) + (p,) for p in sorted(folder.glob("*.md"))]
    vectors = embed(foundry, [f"{m['title']}\n\n{c}" for m, c, _ in docs])
    batch = []
    for (meta, content, p), vec in zip(docs, vectors):
        batch.append({"@search.action": "mergeOrUpload", "id": meta["doc_id"], "doc_id": meta["doc_id"],
                      "title": f"[{meta['doc_id']} | published {meta['published']}] {meta['title']}", "content": content, "account_id": meta.get("account_id", ""),
                      "doc_type": meta["doc_type"], "published": f"{meta['published']}T00:00:00Z",
                      "author_role": meta.get("author_role", ""), "sensitivity": meta["sensitivity"],
                      "source_uri": f"poc://documents/{p.name}", "content_vector": vec})
    r = requests.post(f"https://{search}.search.windows.net/indexes/{index}/docs/index?api-version={API}",
                      headers=h, json={"value": batch})
    r.raise_for_status()
    print(f"index {index}: {len(batch)} documents")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", required=True)
    ap.add_argument("--foundry", required=True)
    a = ap.parse_args()
    h = {"Authorization": f"Bearer {tok('https://search.azure.com')}", "Content-Type": "application/json"}
    base = f"https://{a.search}.search.windows.net"

    load(a.search, a.foundry, "enterprise-docs", ROOT / "data" / "documents", h)
    load(a.search, a.foundry, "restricted-memos", ROOT / "data" / "documents-restricted", h)

    put(f"{base}/knowledgesources/enterprise-docs-ks?api-version={API}", {
        "name": "enterprise-docs-ks", "kind": "searchIndex",
        "description": "Approved internal account notes, segment reports and policies (synthetic).",
        "searchIndexParameters": {
            "searchIndexName": "enterprise-docs", "semanticConfigurationName": "semantic_config",
            "sourceDataFields": [{"name": f} for f in ["doc_id", "title", "account_id", "doc_type", "published",
                                                        "author_role", "source_uri"]],
            "searchFields": [{"name": "content"}, {"name": "title"}]}}, h)
    print("knowledge source enterprise-docs-ks ready")

    put(f"{base}/knowledgebases/enterprise-kb?api-version={API}", {
        "name": "enterprise-kb",
        "description": "Enterprise document knowledge for the governed assistant. Use for explanations, "
                       "account notes, segment commentary and policies. Never use for revenue figures.",
        "knowledgeSources": [{"name": "enterprise-docs-ks"}],
        "outputMode": "extractiveData",
        "retrievalReasoningEffort": {"kind": "minimal"}}, h)
    print("knowledge base enterprise-kb ready")
    out = {"searchEndpoint": base, "knowledgeBase": "enterprise-kb", "apiVersion": API,
           "mcpEndpoint": f"{base}/knowledgebases/enterprise-kb/mcp?api-version={API}",
           "restrictedIndex": "restricted-memos (not attached to any knowledge base)"}
    (ROOT / "evidence" / "foundry-iq.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))

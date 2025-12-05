import os
from typing import List, Dict
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential

from dotenv import load_dotenv
load_dotenv()  # lee las variables del archivo .env

SEARCH_ENDPOINT = os.environ["AZURE_SEARCH_ENDPOINT"]
SEARCH_KEY = os.environ["AZURE_SEARCH_KEY"]
SEARCH_INDEX = os.environ["AZURE_SEARCH_INDEX"]

def retrieve_context(query: str, top: int = 5) -> List[Dict]:
    
    client = SearchClient(
        endpoint=SEARCH_ENDPOINT,
        index_name=SEARCH_INDEX,
        credential=AzureKeyCredential(SEARCH_KEY)
    )
    
    # Búsqueda textual (BM25). Si ya tienes campos vectoriales configurados,
    # puedes combinar con vector search. Para empezar, BM25 es suficiente.
    results = client.search(search_text=query, top=top)
    docs = []
    for r in results:
        docs.append({
            "content": r.get("content") or r.get("text") or r.get("chunk") or "",
            "source": r.get("source") or r.get("metadata_storage_name") or r.get("id"),
            "sourceurl": r.get("sourceurl") or ""
        })
    return docs

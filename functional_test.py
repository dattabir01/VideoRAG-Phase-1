"""
Functional test suite for VideoRAG Phase-1.
Tests every component with real I/O where possible; mocks only GCP calls.
"""
import os
import sys
import json
import base64
import tempfile
import traceback
from unittest.mock import MagicMock, patch

# --------------------------------------------------------------------------- #
# Path setup
# --------------------------------------------------------------------------- #
_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC_ROOT = os.path.join(_HERE, "mnt", "user-data", "outputs", "videorag-phase1")
_API_DIR = os.path.join(_SRC_ROOT, "src", "services", "api_gateway")

sys.path.insert(0, _SRC_ROOT)
sys.path.insert(0, _API_DIR)

os.environ["PROJECT_ID"] = "test-project"
os.environ["REGION"] = "us-central1"
os.environ["DOCUMENT_BUCKET"] = "test-docs"
os.environ["EMBEDDINGS_BUCKET"] = "test-embeddings"
os.environ["PROCESSED_BUCKET"] = "test-processed"

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"

results = []

def check(name, expr, detail=""):
    ok = bool(expr)
    tag = PASS if ok else FAIL
    print(f"  [{tag}] {name}" + (f" — {detail}" if detail else ""))
    results.append((name, ok))
    return ok

def section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# =========================================================================== #
# 1. Logger
# =========================================================================== #
section("1. StructuredLogger")

from src.shared.utils.logger import get_logger, set_correlation_id, get_correlation_id
import io, logging

log = get_logger("test.logger")

# Capture output
buf = io.StringIO()
handler = logging.StreamHandler(buf)
logging.getLogger("test.logger").addHandler(handler)

set_correlation_id("req-abc-123")
log.info("Hello world", key="value", count=42)
log.warning("Watch out", flag=True)

output = buf.getvalue()
try:
    lines = [l for l in output.strip().split("\n") if l]
    parsed = [json.loads(l) for l in lines]
    check("info log is valid JSON", len(parsed) >= 1)
    check("severity field present", all("severity" in p for p in parsed))
    check("correlation_id propagated", all(p.get("correlation_id") == "req-abc-123" for p in parsed))
    check("extra kwargs included", parsed[0].get("key") == "value")
    check("timestamp is ISO format", parsed[0]["timestamp"].endswith("+00:00"))
except Exception as e:
    check("logger output parseable", False, str(e))

# PII redaction
log2 = get_logger("test.pii")
buf2 = io.StringIO()
logging.getLogger("test.pii").addHandler(logging.StreamHandler(buf2))
log2.info("User email is user@example.com and SSN 123-45-6789")
redacted = buf2.getvalue()
parsed2 = json.loads(redacted.strip().split("\n")[0])
check("email redacted", "[EMAIL]" in parsed2["message"])
check("SSN redacted", "[SSN]" in parsed2["message"])
check("original PII not in log", "user@example.com" not in parsed2["message"])


# =========================================================================== #
# 2. TextProcessor
# =========================================================================== #
section("2. TextProcessor — extraction & chunking")

from src.shared.utils.text_processor import TextProcessor

tp = TextProcessor(chunk_size=200, chunk_overlap=50)

with tempfile.TemporaryDirectory() as tmpdir:

    # --- TXT ---
    txt_path = os.path.join(tmpdir, "sample.txt")
    txt_content = (
        "The VideoRAG system is a multi-modal RAG pipeline. "
        "It processes text documents and generates embeddings. "
        "Queries are answered using retrieved context and Gemini. "
        "Phase 1 covers text ingestion and search. "
        "Future phases will add image and video support. "
        "The system runs on Google Cloud Platform. "
        "Vertex AI Search powers the vector store. "
        "Firestore stores document metadata and query history."
    )
    with open(txt_path, "w") as f:
        f.write(txt_content)

    extracted = tp.extract_text(txt_path, "txt")
    check("TXT extraction returns text", len(extracted) > 0)
    check("TXT content matches", "VideoRAG" in extracted)

    cleaned = tp.clean_text(extracted)
    check("clean_text strips extra whitespace", "  " not in cleaned)

    chunks = tp.chunk_text(cleaned)
    check("chunking produces multiple chunks", len(chunks) >= 2)
    check("chunks have required fields", all(
        {"text","chunk_index","char_count"}.issubset(c.keys()) for c in chunks
    ))
    check("chunk indices are sequential", [c["chunk_index"] for c in chunks] == list(range(len(chunks))))
    check("no chunk exceeds chunk_size by too much",
          all(c["char_count"] <= tp.chunk_size * 2 for c in chunks))
    total_chars = sum(c["char_count"] for c in chunks)
    check("total chunked chars >= original (due to overlap)", total_chars >= len(cleaned))
    print(f"         >{len(chunks)} chunks from {len(cleaned)} chars "
          f"(avg {total_chars//len(chunks)} chars/chunk)")

    # --- HTML ---
    html_path = os.path.join(tmpdir, "page.html")
    with open(html_path, "w") as f:
        f.write("<html><body><h1>VideoRAG</h1><p>This is a test page.</p></body></html>")
    html_text = tp.extract_text(html_path, "html")
    check("HTML extraction strips tags", "<html>" not in html_text)
    check("HTML extraction keeps content", "VideoRAG" in html_text)

    # --- unsupported type ---
    try:
        tp.extract_text(txt_path, "csv")
        check("unsupported type raises ValueError", False)
    except ValueError:
        check("unsupported type raises ValueError", True)

    # --- get_metadata ---
    meta = tp.get_metadata(txt_path)
    check("metadata has filename", meta["filename"] == "sample.txt")
    check("metadata has file_size", meta["file_size"] > 0)
    check("metadata has file_type", meta["file_type"] == "txt")


# =========================================================================== #
# 3. API Gateway — all endpoints
# =========================================================================== #
section("3. API Gateway — HTTP endpoints")

from fastapi.testclient import TestClient

mock_vertex  = MagicMock()
mock_search  = MagicMock()
mock_fs      = MagicMock()

with patch("src.shared.utils.vertex_ai.VertexAIService",       return_value=mock_vertex), \
     patch("src.shared.utils.vertex_ai.VertexAISearchService", return_value=mock_search), \
     patch("src.shared.utils.firestore.FirestoreService",       return_value=mock_fs):
    from main import app

with TestClient(app) as client:

    # --- /health ---
    r = client.get("/health")
    check("/health returns 200", r.status_code == 200)
    body = r.json()
    check("/health body has status=healthy", body.get("status") == "healthy")
    check("/health body has environment", "environment" in body)
    check("/health body has timestamp", "timestamp" in body)
    check("/health sets X-Request-ID header", "x-request-id" in r.headers)

    # --- /query — happy path with results ---
    mock_search.search.return_value = [
        {"id": "doc1_chunk_0", "content": "Vertex AI Search indexes vector embeddings.", "score": 0.92, "metadata": {"source": "doc1"}},
        {"id": "doc1_chunk_1", "content": "Gemini generates answers from retrieved context.", "score": 0.87, "metadata": {}},
    ]
    mock_vertex.generate_rag_response.return_value = {
        "answer": "Vertex AI Search indexes embeddings and Gemini generates answers.",
        "context_used": 2,
    }
    mock_fs.save_query_history.return_value = True

    r = client.post("/query", json={"query": "How does VideoRAG work?", "max_results": 5})
    check("/query returns 200", r.status_code == 200)
    body = r.json()
    check("/query body has answer", "answer" in body and len(body["answer"]) > 0)
    check("/query body has sources", "sources" in body and len(body["sources"]) == 2)
    check("/query body has latency_ms", body.get("latency_ms", -1) >= 0)
    check("/query body has request_id", "request_id" in body)
    check("/query sources have id/content/score", all(
        {"id","content","score"}.issubset(s.keys()) for s in body["sources"]
    ))
    check("/query sources truncate content to 500 chars",
          all(len(s["content"]) <= 500 for s in body["sources"]))
    print(f"         >answer: \"{body['answer'][:60]}…\"")
    print(f"         >latency: {body['latency_ms']:.1f} ms, sources: {len(body['sources'])}")

    # --- /query — no results ---
    mock_search.search.return_value = []
    mock_fs.save_query_history.return_value = True

    r = client.post("/query", json={"query": "What is quantum entanglement?"})
    check("/query no-results returns 200", r.status_code == 200)
    body = r.json()
    check("/query no-results returns fallback message",
          "couldn't find" in body.get("answer", "").lower())
    check("/query no-results has empty sources", body.get("sources") == [])

    # --- /query — validation errors ---
    r = client.post("/query", json={"query": ""})
    check("/query empty string returns 422", r.status_code == 422)

    r = client.post("/query", json={})
    check("/query missing query field returns 422", r.status_code == 422)

    r = client.post("/query", json={"query": "x", "max_results": 999})
    check("/query max_results > 20 returns 422", r.status_code == 422)

    r = client.post("/query", json={"query": "x", "max_results": 0})
    check("/query max_results < 1 returns 422", r.status_code == 422)

    # --- /history ---
    mock_fs.get_query_history.return_value = [
        {"query": "How does VideoRAG work?", "response": "...", "timestamp": "2025-01-01T00:00:00Z"},
        {"query": "What is a chunk?",        "response": "...", "timestamp": "2025-01-01T00:01:00Z"},
    ]
    r = client.get("/history")
    check("/history returns 200", r.status_code == 200)
    body = r.json()
    check("/history has history list", "history" in body)
    check("/history has count", body.get("count") == 2)

    r = client.get("/history?user_id=alice&limit=5")
    check("/history with user_id returns 200", r.status_code == 200)
    # verify the firestore call received the filter
    call_kwargs = mock_fs.get_query_history.call_args
    check("/history passes user_id to Firestore", call_kwargs.kwargs.get("user_id") == "alice")
    check("/history passes limit to Firestore",   call_kwargs.kwargs.get("limit") == 5)


# =========================================================================== #
# 4. Cloud Function — text_processor (mocked GCP)
# =========================================================================== #
section("4. Cloud Function — text_processor")

import importlib, types

# Build mocks for all GCP clients used at module level in the function
mock_storage_svc  = MagicMock()
mock_fs_svc       = MagicMock()
mock_publisher    = MagicMock()
future_mock       = MagicMock()
future_mock.result.return_value = None
mock_publisher.publish.return_value = future_mock
mock_publisher.topic_path = MagicMock(return_value="projects/test/topics/embeddings")

os.environ["PUBSUB_TOPIC"] = "projects/test/topics/embeddings"

with patch("src.shared.utils.storage.StorageService",   return_value=mock_storage_svc), \
     patch("src.shared.utils.firestore.FirestoreService", return_value=mock_fs_svc), \
     patch("google.cloud.pubsub_v1.PublisherClient",     return_value=mock_publisher):

    # Force re-import so module-level objects pick up the patches
    if "src.functions.text_processor.main" in sys.modules:
        del sys.modules["src.functions.text_processor.main"]
    sys.path.insert(0, os.path.join(_SRC_ROOT, "src", "functions", "text_processor"))

    tp_func_dir = os.path.join(_SRC_ROOT, "src", "functions", "text_processor")
    if tp_func_dir not in sys.path:
        sys.path.insert(0, tp_func_dir)

    # Patch download_file to write real text to the temp path
    def fake_download(bucket, blob, dest):
        with open(dest, "w") as f:
            f.write(
                "Retrieval-Augmented Generation is a technique. "
                "It combines search with language model generation. "
                "Documents are chunked and embedded. "
                "A vector store indexes the embeddings. "
                "At query time relevant chunks are retrieved. "
                "The language model generates an answer from context."
            )
        return True

    mock_storage_svc.download_file.side_effect = fake_download
    mock_fs_svc.save_document_metadata.return_value = True
    mock_fs_svc.update_document_status.return_value = True

    # Build a fake CloudEvent
    cloud_event = MagicMock()
    cloud_event.data = {"bucket": "test-docs", "name": "rag_intro.txt"}

    with patch("src.shared.utils.storage.StorageService",    return_value=mock_storage_svc), \
         patch("src.shared.utils.firestore.FirestoreService",  return_value=mock_fs_svc), \
         patch("google.cloud.pubsub_v1.PublisherClient",      return_value=mock_publisher):

        tp_mod_path = os.path.join(_SRC_ROOT, "src", "functions", "text_processor", "main.py")
        spec = importlib.util.spec_from_file_location("tp_main", tp_mod_path)
        tp_mod = importlib.util.module_from_spec(spec)
        # Inject patched objects before exec
        tp_mod.storage_service   = mock_storage_svc
        tp_mod.firestore_service = mock_fs_svc
        tp_mod.publisher         = mock_publisher
        # We need to exec so module-level code runs with patches
        # Use direct call after wiring:
        import importlib.util

        # Directly call the handler
        try:
            # Load and patch the text_processor module
            import src.functions.text_processor.main as tp_fn_mod

            # Replace module-level service instances with mocks
            tp_fn_mod.storage_service   = mock_storage_svc
            tp_fn_mod.firestore_service = mock_fs_svc
            tp_fn_mod.publisher         = mock_publisher

            tp_fn_mod.process_text_document(cloud_event)

            check("process_text_document runs without error", True)
            check("save_document_metadata called", mock_fs_svc.save_document_metadata.called)
            check("download_file called", mock_storage_svc.download_file.called)

            pub_calls = mock_publisher.publish.call_count
            check("publish called at least once (chunks sent to Pub/Sub)", pub_calls >= 1,
                  f"{pub_calls} publish calls")

            status_calls = [str(c) for c in mock_fs_svc.update_document_status.call_args_list]
            final_statuses = [c for c in status_calls if "embedding_pending" in c]
            check("final status set to embedding_pending", len(final_statuses) >= 1)
            print(f"         >{pub_calls} chunks published to Pub/Sub")

        except Exception as e:
            check("process_text_document runs without error", False, str(e))
            traceback.print_exc()

    # Unsupported file type should be skipped silently
    mock_publisher.publish.reset_mock()
    mock_fs_svc.save_document_metadata.reset_mock()
    cloud_event2 = MagicMock()
    cloud_event2.data = {"bucket": "test-docs", "name": "video.mp4"}
    try:
        tp_fn_mod.process_text_document(cloud_event2)
        check("mp4 file skipped (no metadata saved)", not mock_fs_svc.save_document_metadata.called)
        check("mp4 file skipped (no publish)", not mock_publisher.publish.called)
    except Exception as e:
        check("mp4 file skipped gracefully", False, str(e))


# =========================================================================== #
# 5. Cloud Function — embedding_generator (mocked GCP)
# =========================================================================== #
section("5. Cloud Function — embedding_generator")

mock_vertex_svc = MagicMock()
mock_vertex_svc.generate_embeddings.return_value = [[0.1] * 768]
mock_fs_emb = MagicMock()
mock_fs_emb.save_chunk_metadata.return_value = True
mock_fs_emb.update_document_status.return_value = True

with patch("src.shared.utils.vertex_ai.VertexAIService",        return_value=mock_vertex_svc), \
     patch("src.shared.utils.firestore.FirestoreService",         return_value=mock_fs_emb), \
     patch("google.cloud.aiplatform.init"),                                              \
     patch("vertexai.init"):

    import src.functions.embedding_generator.main as emb_mod
    emb_mod.vertex_service   = mock_vertex_svc
    emb_mod.firestore_service = mock_fs_emb

    msg_payload = {
        "document_id": "rag_intro",
        "chunk_index": 0,
        "text": "Retrieval-Augmented Generation combines search with LLMs.",
        "metadata": {"filename": "rag_intro.txt", "file_type": "txt"},
    }
    encoded = base64.b64encode(json.dumps(msg_payload).encode()).decode()
    cloud_event3 = MagicMock()
    cloud_event3.data = {"message": {"data": encoded}}

    try:
        emb_mod.generate_embeddings(cloud_event3)
        check("generate_embeddings runs without error", True)
        check("generate_embeddings called on vertex_service",
              mock_vertex_svc.generate_embeddings.called)
        emb_args = mock_vertex_svc.generate_embeddings.call_args[0][0]
        check("correct text passed to embedder", emb_args[0] == msg_payload["text"])
        check("save_chunk_metadata called", mock_fs_emb.save_chunk_metadata.called)

        chunk_call = mock_fs_emb.save_chunk_metadata.call_args
        saved_doc_id   = chunk_call[0][0]
        saved_chunk_id = chunk_call[0][1]
        check("correct document_id saved", saved_doc_id == "rag_intro")
        check("correct chunk_id saved",    saved_chunk_id == "0")

        status_calls = [str(c) for c in mock_fs_emb.update_document_status.call_args_list]
        check("status updated to indexed", any("indexed" in c for c in status_calls))
        print(f"         >embedding dim: {len(mock_vertex_svc.generate_embeddings.return_value[0])}")

    except Exception as e:
        check("generate_embeddings runs without error", False, str(e))
        traceback.print_exc()

    # Test error handling: bad message payload
    bad_event = MagicMock()
    bad_event.data = {"message": {"data": base64.b64encode(b"not json").decode()}}
    try:
        emb_mod.generate_embeddings(bad_event)
        check("malformed message raises error", False, "expected exception")
    except Exception:
        check("malformed message raises error", True)


# =========================================================================== #
# Summary
# =========================================================================== #
section("SUMMARY")
passed = sum(1 for _, ok in results if ok)
failed = sum(1 for _, ok in results if not ok)
total  = len(results)
print(f"\n  Passed: {passed}/{total}")
if failed:
    print(f"  Failed ({failed}):")
    for name, ok in results:
        if not ok:
            print(f"    - {name}")
print()
sys.exit(0 if failed == 0 else 1)

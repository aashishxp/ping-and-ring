# document_processor.py

import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ping_and_ring.config import settings
from ping_and_ring.constants import BAREONN_DOCUMENTS_DIR, PROJECT_ROOT
from ping_and_ring.utils.exception import AgentException
from ping_and_ring.utils.logger import get_logger

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".md", ".txt"})
_READ_CHUNK_BYTES = 65_536


@dataclass(slots=True)
class FileMetadata:
    """File-level metadata and hashes matching the vector.ingested_files schema."""

    source_id: str
    file_name: str
    file_hash: str
    doc_type: str
    config_hash: str


@dataclass(slots=True)
class ProcessedFile:
    """Result of processing a source file into metadata and deterministic Document chunks."""

    metadata: FileMetadata
    documents: list[Document]


def normalize_text(text: str) -> str:
    """Normalizes line endings and trims surrounding whitespace for stable hashing."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def compute_file_hash(file_path: Path) -> str:
    """Computes the SHA-256 hex digest of a file's raw bytes."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while chunk := fh.read(_READ_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def compute_config_hash(embedding_defaults: dict[str, Any]) -> str:
    """Computes a deterministic SHA-256 hash over embedding and splitting settings."""
    relevant = {
        "model": embedding_defaults.get("model"),
        "model_kwargs": dict(embedding_defaults.get("model_kwargs", {})),
        "text_splitting_kwargs": dict(embedding_defaults.get("text_splitting_kwargs", {})),
    }
    payload = json.dumps(relevant, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def make_chunk_id(source_id: str, normalized_text: str) -> str:
    """Builds a deterministic per-file chunk ID: sha256(f'{source_id}:{normalized_text}')."""
    payload = f"{source_id}:{normalized_text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def resolve_source_id(file_path: Path, base_dir: Path = PROJECT_ROOT) -> str:
    """Returns a normalized POSIX source_id relative to base_dir when possible."""
    resolved_file = file_path.resolve()
    resolved_base = base_dir.resolve()
    try:
        return resolved_file.relative_to(resolved_base).as_posix()
    except ValueError:
        return resolved_file.as_posix()


_VERSION_SUFFIX_RE = re.compile(r"_v\d+$")


def resolve_doc_type(file_path: Path, doc_type_mapping: dict[str, str]) -> str:
    """Deterministically resolves doc_type from config mapping using the unversioned stem."""
    base_name = _VERSION_SUFFIX_RE.sub("", file_path.stem)
    for candidate in (file_path.name, file_path.stem, base_name):
        if candidate in doc_type_mapping:
            return str(doc_type_mapping[candidate])
    raise ValueError(
        f"No doc_type mapping found for '{file_path.name}' (base key '{base_name}'). "
        "Pass doc_type explicitly or add it to rag.doc_type_mapping in config.yaml."
    )


class DocumentProcessor:
    """Loads source files, computes tracking hashes, and splits them into deterministic Documents."""

    def __init__(
        self,
        embedding_defaults: dict[str, Any] | None = None,
        doc_type_mapping: dict[str, str] | None = None,
        base_dir: Path = PROJECT_ROOT,
    ) -> None:
        self.logger = get_logger(name="rag.document_processor")
        self.embedding_defaults = (
            dict(embedding_defaults) if embedding_defaults is not None else dict(settings.embedding_defaults)
        )
        self.doc_type_mapping = (
            dict(doc_type_mapping)
            if doc_type_mapping is not None
            else dict(settings.rag_defaults.get("doc_type_mapping", {}))
        )
        self.base_dir = base_dir
        self.config_hash = compute_config_hash(self.embedding_defaults)

        splitting_kwargs = dict(self.embedding_defaults.get("text_splitting_kwargs", {}))
        self.text_splitter = RecursiveCharacterTextSplitter(**splitting_kwargs)

    # ------------------------------------------------------------------
    # Step 1: File processing & metadata for vector.ingested_files
    # ------------------------------------------------------------------

    def extract_file_metadata(
        self,
        file_path: str | Path,
        doc_type: str | None = None,
        source_id: str | None = None,
    ) -> FileMetadata:
        """Validates a source file and extracts its tracking metadata and hashes."""
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Source file not found: {path}")

        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise ValueError(f"Unsupported file extension '{ext}' for {path.name}. Supported: {supported}")

        resolved_source_id = source_id or resolve_source_id(path, base_dir=self.base_dir)
        resolved_doc_type = doc_type or resolve_doc_type(path, self.doc_type_mapping)
        file_hash = compute_file_hash(path)

        return FileMetadata(
            source_id=resolved_source_id,
            file_name=path.name,
            file_hash=file_hash,
            doc_type=resolved_doc_type,
            config_hash=self.config_hash,
        )

    # ------------------------------------------------------------------
    # Step 2: Document creation & deterministic chunking
    # ------------------------------------------------------------------

    def _load_sections(self, file_path: Path) -> list[tuple[str, dict[str, Any]]]:
        """Extracts text sections and section-level metadata from a supported file."""
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            sections: list[tuple[str, dict[str, Any]]] = []
            with pymupdf.open(file_path) as pdf:
                for page_num, page in enumerate(pdf, start=1):
                    text = normalize_text(page.get_text("text"))
                    if text:
                        sections.append((text, {"page": page_num}))
            return sections

        if ext in {".md", ".txt"}:
            text = normalize_text(file_path.read_text(encoding="utf-8"))
            return [(text, {})] if text else []

        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Unsupported file extension '{ext}'. Supported: {supported}")

    def build_documents(self, file_path: str | Path, file_meta: FileMetadata) -> list[Document]:
        """Splits a file into normalized LangChain Documents with per-file deterministic IDs."""
        path = Path(file_path)
        try:
            sections = self._load_sections(path)
            documents: list[Document] = []
            seen_ids: set[str] = set()
            chunk_index = 0

            for section_text, section_meta in sections:
                for raw_chunk in self.text_splitter.split_text(section_text):
                    normalized_chunk = normalize_text(raw_chunk)
                    if not normalized_chunk:
                        continue

                    chunk_id = make_chunk_id(file_meta.source_id, normalized_chunk)
                    if chunk_id in seen_ids:
                        continue
                    seen_ids.add(chunk_id)

                    metadata: dict[str, Any] = {
                        "doc_type": file_meta.doc_type,
                        "source_id": file_meta.source_id,
                        "file_name": file_meta.file_name,
                        "file_hash": file_meta.file_hash,
                        "config_hash": file_meta.config_hash,
                        "chunk_index": chunk_index,
                        **section_meta,
                    }
                    documents.append(Document(id=chunk_id, page_content=normalized_chunk, metadata=metadata))
                    chunk_index += 1

            self.logger.info(f"Processed '{file_meta.source_id}' ({file_meta.doc_type}) into {len(documents)} chunks.")
            return documents
        except Exception as e:
            self.logger.error(f"Failed to build documents for '{path}': {e}")
            raise AgentException(e, sys) from e

    def process_file(
        self,
        file_path: str | Path,
        doc_type: str | None = None,
        source_id: str | None = None,
    ) -> ProcessedFile:
        """Runs file metadata extraction and Document chunking for a single file."""
        try:
            file_meta = self.extract_file_metadata(file_path, doc_type=doc_type, source_id=source_id)
            documents = self.build_documents(file_path, file_meta)
            return ProcessedFile(metadata=file_meta, documents=documents)
        except Exception as e:
            self.logger.error(f"Failed to process file '{file_path}': {e}")
            raise AgentException(e, sys) from e

    def process_directory(
        self,
        directory: str | Path = BAREONN_DOCUMENTS_DIR,
        doc_type: str | None = None,
        recursive: bool = True,
    ) -> list[ProcessedFile]:
        """Processes all supported files in a directory (defaults to BAREONN_DOCUMENTS_DIR)."""
        dir_path = Path(directory)
        if not dir_path.is_dir():
            raise NotADirectoryError(f"Directory not found: {dir_path}")

        iterator = dir_path.rglob("*") if recursive else dir_path.glob("*")
        files = sorted(p for p in iterator if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)

        results: list[ProcessedFile] = []
        for file_path in files:
            results.append(self.process_file(file_path, doc_type=doc_type))
        return results

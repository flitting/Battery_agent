"""Build the persisted vector store for cleaned papers in ``papers/``."""

import os
import re
from collections import Counter
from pathlib import Path

import pymupdf
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


BASE_DIR = Path(__file__).resolve().parent
PAPERS_DIR = BASE_DIR / "papers"
VECTOR_DB_DIR = BASE_DIR / "vector_db" / "papers"
COLLECTION_NAME = "papers"
HEADER_CROP_RATIO = 0.08
FOOTER_CROP_RATIO = 0.08
MAX_REPEATED_LINE_LENGTH = 120
MIN_REPEATED_LINE_COUNT = 3
MARGIN_BLOCK_WIDTH_RATIO = 0.28
MAX_MARGIN_BLOCK_LENGTH = 420
SEARCH_CANDIDATE_MULTIPLIER = 5
MIN_SEARCH_CANDIDATES = 12
MIN_TOPIC_SECTION_CHARS = 360
MIN_CHUNK_LENGTH = 180
EMBEDDING_MODEL_NAME = os.environ.get(
    "EMBEDDING_MODEL_NAME",
    "sentence-transformers/all-MiniLM-L6-v2",
)

REFERENCE_HEADING_PATTERN = re.compile(
    r"""
    ^\s*
    (
        references
        |bibliography
        |literature\s+cited
        |reference\s+list
        |参考文献
    )
    (?=\s|$)
    """,
    re.IGNORECASE | re.MULTILINE | re.VERBOSE,
)
URL_PATTERN = re.compile(
    r"""
    (?:
        https?://
        |www\.
        |(?:dx\.)?doi\.org/
    )
    \S*
    |
    \b[\w.-]+\.(?:com|org|net|edu|gov|cn|uk|de|ch|eu|io)/\S+
    """,
    re.IGNORECASE | re.VERBOSE,
)
DOI_PATTERN = re.compile(r"\bdoi\s*:?\s*\S+", re.IGNORECASE)
BROKEN_FOOTER_FRAGMENT_PATTERN = re.compile(
    r"""
    (?:Downloaded|Terms|Conditions|Wiley|Library)
    |\[\d{2}/\d{2}/\d{4}\]\.?
    """,
    re.VERBOSE,
)
CONTROL_CHARACTER_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
CAPTION_START_PATTERN = re.compile(
    r"^\s*(?:fig(?:ure)?\.?\s*\d+|table\s*(?:\d+|[ivxlcdm]+)|histogram\b)",
    re.IGNORECASE,
)
SECTION_HEADING_PATTERN = re.compile(
    r"""
    ^\s*
    (?:
        (?:\d+\.(?:\d+\.){0,4}|\d+(?:\.\d+){1,4}\.?)\s+[a-z]
        |abstract\b
        |keywords?\b
        |introduction\b
        |conclusions?\b
        |discussion\b
        |results?\b
        |methods?\b
        |experimental\b
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)
WORD_PATTERN = re.compile(r"[a-z][a-z0-9+/-]{2,}", re.IGNORECASE)
NOISE_LINE_PATTERNS = (
    re.compile(r"^\s*downloaded\s+from\b.*$", re.IGNORECASE),
    re.compile(r"^\s*see\s+the\s+terms\s+and\s+conditions\b.*$", re.IGNORECASE),
    re.compile(r"^.*\bterms\s+and\s+conditions\b.*$", re.IGNORECASE),
    re.compile(r"^.*\bonline\s+library\b.*$", re.IGNORECASE),
    re.compile(r"^\s*doi\s*:?\s*.*$", re.IGNORECASE),
    re.compile(r"^\s*(?:copyright\s*)?©\s*\d{4}.*$", re.IGNORECASE),
    re.compile(r"^\s*\d+\s*$"),
    re.compile(r"^\s*page\s+\d+\s*$", re.IGNORECASE),
    re.compile(r"^\s*citation\s*:.*$", re.IGNORECASE),
    re.compile(r"^\s*(?:academic\s+)?editor\s*:.*$", re.IGNORECASE),
    re.compile(r"^\s*(?:received|accepted|published)\s*:.*$", re.IGNORECASE),
    re.compile(r"^\s*publisher(?:'s)?\s+note\s*:.*$", re.IGNORECASE),
    re.compile(r"^\s*(?:licensee|attribution)\b.*$", re.IGNORECASE),
    re.compile(r"^\s*this\s+article\s+is\s+an\s+open\s+access\b.*$", re.IGNORECASE),
)
RETRIEVAL_NOISE_PATTERNS = (
    (re.compile(r"\bfig(?:ure)?\.?\s*\d+", re.IGNORECASE), 0.22),
    (re.compile(r"\bhistogram\b", re.IGNORECASE), 0.24),
    (re.compile(r"\bcalculat(?:e|ed|es|ing|ion|ions)\b", re.IGNORECASE), 0.10),
    (re.compile(r"\bwh\s*(?:/|\s)\s*kg(?:\s*[-−/]\s*1)?\b", re.IGNORECASE), 0.18),
    (re.compile(r"\btable\s*(?:\d+|[ivxlcdm]+)\b", re.IGNORECASE), 0.12),
    (
        re.compile(
            r"\bmanufacturer\b[\s\S]{0,400}\b(?:capacity|product\s+number|voltage)\b",
            re.IGNORECASE,
        ),
        0.22,
    ),
    (re.compile(r"\b(?:schematic|equation)\b", re.IGNORECASE), 0.07),
)
TOPIC_KEYWORDS = (
    (
        "cell_components",
        (
            "cell component",
            "battery component",
            "battery structure",
            "cell structure",
            "cell construction",
            "cathode",
            "anode",
            "positive electrode",
            "negative electrode",
        ),
    ),
    (
        "separator_electrolyte",
        (
            "separator",
            "electrolyte",
            "ionic conductivity",
            "ion transport",
            "solid electrolyte",
        ),
    ),
    (
        "current_collector_packaging",
        (
            "current collector",
            "cell packaging",
            "packaging",
            "pouch cell",
            "cell can",
            "casing",
            "terminal tab",
        ),
    ),
    (
        "sei_interface",
        (
            "solid electrolyte interphase",
            "interphase",
            "sei",
        ),
    ),
    (
        "state_of_health",
        (
            "state of health",
            "soh",
            "remaining useful life",
            "capacity fade",
            "health estimation",
        ),
    ),
)

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1100,
    chunk_overlap=120,
    separators=[
        "\n\n",
        "\n",
        "。",
        ". ",
        " ",
        "",
    ],
)


def create_embeddings() -> HuggingFaceEmbeddings:
    """Create the embedding model shared by indexing and retrieval."""
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        encode_kwargs={"normalize_embeddings": True},
    )


def load_vector_store() -> Chroma:
    """Open the persisted paper vector store for retrieval."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        persist_directory=str(VECTOR_DB_DIR),
        embedding_function=create_embeddings(),
        collection_metadata={"hnsw:space": "cosine"},
    )


def rag_search(searched_str: str, k: int = 4) -> list[dict[str, object]]:
    """Return paper chunks relevant to a routed battery question."""
    if not isinstance(searched_str, str) or not searched_str.strip():
        raise ValueError("searched_str must be a non-empty string.")
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("k must be a positive integer.")

    candidates = load_vector_store().similarity_search_with_score(
        searched_str,
        k=max(MIN_SEARCH_CANDIDATES, k * SEARCH_CANDIDATE_MULTIPLIER),
    )
    documents = rerank_search_results(searched_str, candidates)[:k]
    return [
        {
            "content": document.page_content,
            "metadata": dict(document.metadata),
        }
        for document in documents
    ]


def rerank_search_results(
    searched_str: str,
    candidates: list[tuple[Document, float]],
) -> list[Document]:
    """Prefer coherent text candidates over caption and calculation fragments."""
    ranked_candidates = []

    for document, vector_distance in candidates:
        rerank_distance = float(vector_distance)
        rerank_distance += retrieval_noise_penalty(searched_str, document.page_content)
        rerank_distance -= keyword_overlap_bonus(searched_str, document.page_content)
        ranked_candidates.append((rerank_distance, document))

    ranked_candidates.sort(key=lambda candidate: candidate[0])
    body_chunks = [
        document
        for _, document in ranked_candidates
        if not starts_with_caption(document.page_content)
    ]
    caption_chunks = [
        document
        for _, document in ranked_candidates
        if starts_with_caption(document.page_content)
    ]
    return body_chunks + caption_chunks


def retrieval_noise_penalty(searched_str: str, text: str) -> float:
    """Score text likely to be poor answer evidence for an overview query."""
    penalty = 0.0
    for pattern, weight in RETRIEVAL_NOISE_PATTERNS:
        if pattern.search(text) and not pattern.search(searched_str):
            penalty += weight
    if starts_with_caption(text):
        penalty += 0.4
    return penalty


def keyword_overlap_bonus(searched_str: str, text: str) -> float:
    """Give embedding candidates a small lexical tie-breaker."""
    query_terms = {
        term.lower()
        for term in WORD_PATTERN.findall(searched_str)
        if term.lower() not in {"battery", "batteries", "literature", "paper"}
    }
    if not query_terms:
        return 0.0

    lower_text = text.lower()
    overlap_count = sum(term in lower_text for term in query_terms)
    return min(0.2, overlap_count * 0.035)


def starts_with_caption(text: str) -> bool:
    """Return whether a chunk or PDF block starts as a figure/table caption."""
    return bool(CAPTION_START_PATTERN.match(text.lstrip()))


def normalize_line(line: str) -> str:
    """Collapse PDF extraction spacing so repeated lines compare reliably."""
    return " ".join(line.split())


def body_clip(page: pymupdf.Page) -> pymupdf.Rect:
    """Return the page area kept for body extraction."""
    rect = page.rect
    return pymupdf.Rect(
        rect.x0,
        rect.y0 + rect.height * HEADER_CROP_RATIO,
        rect.x1,
        rect.y1 - rect.height * FOOTER_CROP_RATIO,
    )


def extract_body_texts(pdf: pymupdf.Document) -> list[str]:
    """Extract body blocks while clipping headers and footers."""
    page_texts: list[str] = []
    for page in pdf:
        page_texts.append(extract_body_text(page))
    return page_texts


def extract_body_text(page: pymupdf.Page) -> str:
    """Extract ordered text blocks without interleaving double-column lines."""
    clip = body_clip(page)
    try:
        blocks = page.get_text("blocks", clip=clip, sort=True)
    except TypeError:
        blocks = page.get_text("blocks", clip=clip)

    text_blocks = []
    for block in blocks:
        if len(block) > 6 and block[6] != 0:
            continue

        text = CONTROL_CHARACTER_PATTERN.sub("", str(block[4]))
        if is_noise_block(page, block, text):
            continue
        if text.strip():
            text_blocks.append(text.strip())

    return "\n\n".join(text_blocks)


def is_noise_block(page: pymupdf.Page, block: tuple[object, ...], text: str) -> bool:
    """Remove narrow margin furniture and figure/table captions early."""
    normalized_text = normalize_line(text)
    if not normalized_text or starts_with_caption(normalized_text):
        return True
    if page.number == 0 and (
        normalized_text.count("@") >= 2
        or "correspondence:" in normalized_text.lower()
    ):
        return True

    x0 = float(block[0])
    x1 = float(block[2])
    width = x1 - x0
    page_width = page.rect.width
    touches_margin = (
        x0 <= page.rect.x0 + page_width * 0.10
        or x1 >= page.rect.x1 - page_width * 0.10
    )
    is_short_margin_block = (
        page.number == 0
        and touches_margin
        and width <= page_width * MARGIN_BLOCK_WIDTH_RATIO
        and len(normalized_text) <= MAX_MARGIN_BLOCK_LENGTH
    )
    return is_short_margin_block


def detect_repeated_lines(page_texts: list[str]) -> set[str]:
    """Find short lines repeated across pages, usually running PDF furniture."""
    line_counter: Counter[str] = Counter()

    for page_text in page_texts:
        unique_lines = {
            normalize_line(line)
            for line in page_text.splitlines()
            if normalize_line(line)
        }
        for line in unique_lines:
            if len(line) <= MAX_REPEATED_LINE_LENGTH:
                line_counter[line] += 1

    return {
        line
        for line, count in line_counter.items()
        if count >= MIN_REPEATED_LINE_COUNT
    }


def remove_links(line: str) -> str:
    """Remove standalone URLs and DOI tokens from a line."""
    line = URL_PATTERN.sub("", line)
    line = DOI_PATTERN.sub("", line)
    return line.strip(" \t,;:-()[]")


def remove_broken_footer_fragments(line: str) -> str:
    """Remove footer words that PDF extraction can splice into body lines."""
    line = BROKEN_FOOTER_FRAGMENT_PATTERN.sub("", line)
    return normalize_line(line)


def clean_page_text(text: str, repeated_lines: set[str]) -> str:
    """Remove PDF furniture while keeping block paragraphs intact."""
    cleaned_blocks = []

    for block in re.split(r"\n\s*\n", text):
        if starts_with_caption(block):
            continue

        cleaned_lines = []
        for line in block.splitlines():
            line = normalize_line(line)
            if not line or line in repeated_lines:
                continue
            if starts_with_caption(line):
                continue
            if any(pattern.search(line) for pattern in NOISE_LINE_PATTERNS):
                continue

            line = remove_broken_footer_fragments(line)
            line = remove_links(line)
            if line:
                cleaned_lines.append(line)

        paragraph = merge_wrapped_lines(cleaned_lines)
        if paragraph:
            cleaned_blocks.append(paragraph)

    return "\n\n".join(cleaned_blocks)


def merge_wrapped_lines(lines: list[str]) -> str:
    """Join PDF line wraps and repair line-end hyphenation within one block."""
    paragraph = ""

    for line in lines:
        if not paragraph:
            paragraph = line
        elif paragraph.endswith("-"):
            paragraph = f"{paragraph[:-1]}{line}"
        else:
            paragraph = f"{paragraph} {line}"

    return normalize_line(paragraph)


def remove_references_section(documents: list[Document]) -> list[Document]:
    """Drop the references heading and all following pages for one paper."""
    cleaned_documents = []

    for document in documents:
        match = REFERENCE_HEADING_PATTERN.search(document.page_content)
        if not match:
            cleaned_documents.append(document)
            continue

        text_before_references = document.page_content[: match.start()].strip()
        if text_before_references:
            cleaned_documents.append(
                Document(
                    page_content=text_before_references,
                    metadata=document.metadata,
                )
            )
        break

    return cleaned_documents


def load_clean_pdf_pages(pdf_path: Path) -> list[Document]:
    """Load one PDF as cleaned page documents before chunk splitting."""
    with pymupdf.open(pdf_path) as pdf:
        page_texts = extract_body_texts(pdf)

    repeated_lines = detect_repeated_lines(page_texts)
    page_documents = []

    for page_number, page_text in enumerate(page_texts, start=1):
        page_text = clean_page_text(page_text, repeated_lines)
        if page_text:
            page_documents.append(
                Document(
                    page_content=page_text,
                    metadata={"source": str(pdf_path), "page": page_number},
                )
            )

    return remove_references_section(page_documents)


def load_clean_paper_pages() -> list[Document]:
    """Load all paper PDFs after body extraction and paper-noise cleaning."""
    pdf_paths = sorted(PAPERS_DIR.glob("*.pdf"))
    if not pdf_paths:
        raise ValueError(f"No PDFs were found in: {PAPERS_DIR}")

    pages = []
    for pdf_path in pdf_paths:
        pages.extend(load_clean_pdf_pages(pdf_path))
    return pages


def infer_chunk_topic(text: str) -> str:
    """Assign a coarse battery topic for topic breaks and retrieval metadata."""
    lower_text = text.lower()
    topic_scores = [
        (sum(keyword in lower_text for keyword in keywords), topic)
        for topic, keywords in TOPIC_KEYWORDS
    ]
    score, topic = max(topic_scores)
    if score == 0:
        return "general"
    return topic


def looks_like_section_heading(paragraph: str) -> bool:
    """Recognize short paper headings before topic-aware chunk splitting."""
    normalized_paragraph = normalize_line(paragraph)
    return (
        len(normalized_paragraph) <= 120
        and bool(SECTION_HEADING_PATTERN.match(normalized_paragraph))
    )


def create_section_document(
    source: str,
    paragraphs: list[str],
    start_page: int,
    end_page: int,
    heading: str,
    topic: str,
) -> Document:
    """Build one section-level document before size-based chunking."""
    metadata: dict[str, object] = {
        "source": source,
        "page": start_page,
        "page_end": end_page,
        "topic": topic,
    }
    if heading:
        metadata["section"] = heading
    return Document(page_content="\n\n".join(paragraphs), metadata=metadata)


def split_pages_into_sections(pages: list[Document]) -> list[Document]:
    """Keep sections and battery component topics together before chunking."""
    sections = []
    source = ""
    paragraphs: list[str] = []
    heading = ""
    topic = "general"
    start_page = 0
    end_page = 0

    def flush_section() -> None:
        nonlocal paragraphs, start_page, end_page, topic
        if paragraphs:
            sections.append(
                create_section_document(
                    source,
                    paragraphs,
                    start_page,
                    end_page,
                    heading,
                    topic,
                )
            )
        paragraphs = []
        start_page = 0
        end_page = 0
        topic = "general"

    for page in pages:
        page_source = str(page.metadata["source"])
        page_number = int(page.metadata["page"])
        if source and page_source != source:
            flush_section()
            heading = ""
        source = page_source

        for paragraph in re.split(r"\n\s*\n", page.page_content):
            paragraph = paragraph.strip()
            if not paragraph:
                continue

            if looks_like_section_heading(paragraph):
                flush_section()
                heading = normalize_line(paragraph)

            paragraph_topic = infer_chunk_topic(f"{heading}\n{paragraph}")
            current_length = sum(len(item) for item in paragraphs)
            starts_new_topic = (
                paragraphs
                and current_length >= MIN_TOPIC_SECTION_CHARS
                and paragraph_topic != "general"
                and topic != "general"
                and paragraph_topic != topic
            )
            if starts_new_topic:
                flush_section()

            if not start_page:
                start_page = page_number
            end_page = page_number
            paragraphs.append(paragraph)
            if topic == "general" and paragraph_topic != "general":
                topic = paragraph_topic

    flush_section()
    return sections


def build_topic_chunks(pages: list[Document]) -> list[Document]:
    """Split paper sections into coherent chunks with topic/noise metadata."""
    section_documents = split_pages_into_sections(pages)
    chunks = []

    for chunk in text_splitter.split_documents(section_documents):
        text = chunk.page_content.strip()
        if len(text) < MIN_CHUNK_LENGTH:
            continue

        metadata = dict(chunk.metadata)
        metadata["topic"] = infer_chunk_topic(
            f"{metadata.get('section', '')}\n{text}"
        )
        metadata["retrieval_noise"] = round(retrieval_noise_penalty("", text), 3)
        chunks.append(Document(page_content=text, metadata=metadata))

    return chunks


def build_vector_store() -> Chroma:
    """Clean paper PDFs, split them into chunks, and rebuild the vector store."""
    if not PAPERS_DIR.is_dir():
        raise FileNotFoundError(f"Paper directory does not exist: {PAPERS_DIR}")

    pages = load_clean_paper_pages()
    if not pages:
        raise ValueError(f"No cleaned PDF pages were loaded from: {PAPERS_DIR}")

    chunks = build_topic_chunks(pages)
    if not chunks:
        raise ValueError(f"No text chunks were created from PDFs in: {PAPERS_DIR}")

    vector_store = load_vector_store()
    vector_store.reset_collection()
    vector_store.add_documents(chunks)

    print(
        f"Indexed {len(chunks)} chunks from {len(pages)} cleaned PDF pages into "
        f"{VECTOR_DB_DIR}."
    )
    return vector_store


if __name__ == "__main__":
    build_vector_store()

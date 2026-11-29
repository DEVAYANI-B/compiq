import re
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Matches numbered clauses like "1.", "1.1", "Section 3:", "Article IV" etc.
_SECTION_PATTERN = re.compile(
    r"(?=\n\s*(?:\d+(?:\.\d+)*\.?\s+|Section\s+\d+|Article\s+[IVXLC]+|Clause\s+\d+)[A-Z])"
)

PARENT_CHUNK_SIZE = 2400
CHILD_CHUNK_SIZE = 600
CHILD_OVERLAP = 100


def _section_split(text: str) -> list[str]:
    """Split on actual numbered clauses/sections rather than raw character counts."""
    parts = _SECTION_PATTERN.split(text)
    parts = [p.strip() for p in parts if p.strip()]
    return parts if len(parts) > 1 else [text]


def chunk_text(text: str, doc_name: str, doc_type: str) -> list[dict]:
    """
    Hierarchical, section-aware chunking:
      1. Split on numbered clauses/sections where possible.
      2. Group section text into ~PARENT_CHUNK_SIZE "parent" chunks for context.
      3. Split each parent into smaller ~CHILD_CHUNK_SIZE "child" chunks used for
         embedding/matching; each child stores a reference to its parent text so
         retrieval can expand a matched child back out to full parent context.
    """
    sections = _section_split(text)

    parent_splitter = RecursiveCharacterTextSplitter(
        chunk_size=PARENT_CHUNK_SIZE, chunk_overlap=200, separators=["\n\n", "\n", ". ", " "]
    )
    child_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHILD_CHUNK_SIZE, chunk_overlap=CHILD_OVERLAP, separators=["\n\n", "\n", ". ", " "]
    )

    joined = "\n\n".join(sections)
    parents = parent_splitter.split_text(joined)

    chunks = []
    chunk_index = 0
    for parent_idx, parent_text in enumerate(parents):
        children = child_splitter.split_text(parent_text)
        for child_text in children:
            chunks.append(
                {
                    "text": child_text,
                    "parent_text": parent_text,
                    "metadata": {
                        "doc_name": doc_name,
                        "doc_type": doc_type,
                        "chunk_index": chunk_index,
                        "parent_index": parent_idx,
                    },
                }
            )
            chunk_index += 1
    return chunks

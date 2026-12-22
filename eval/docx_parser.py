"""
DOCX Proposal Parser for Evaluation Experiment.

Parses .docx files submitted by participants, handling two formats:
1. Single-response files (one LLM response per file) — participants who saved each LLM response separately
2. Multi-response files (multiple LLM responses per file) — participants who saved several responses in one document

Extracts metadata (participant, LLM, prompt type) from filenames and in-document
section headers. Returns structured ProposalEntry objects.
"""

import re
import structlog
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document

logger = structlog.get_logger(__name__)

# LLM detection patterns (case-insensitive)
LLM_PATTERNS: dict[str, list[str]] = {
    "chatgpt": [
        r"\bchat[\s\-_]?gpt\b",
        r"\bgpt[\s\-_]?4o?\b",
        r"\bgpt\b",
        r"\bopenai\b",
    ],
    "claude": [
        r"\bclaude\b",
        r"\banthropic\b",
    ],
    "gemini": [
        r"\bgemini\b",
        r"\bgoogle\s+gemini\b",
    ],
}

# Prompt type detection patterns
_PATTERN_PROMPT_A = r"\bprompt[\s_\-]*a\b"
_PATTERN_PROMPT_B = r"\bprompt[\s_\-]*b\b"

PROMPT_PATTERNS: dict[str, list[str]] = {
    "prompt_a": [_PATTERN_PROMPT_A, _PATTERN_PROMPT_A],
    "prompt_b": [_PATTERN_PROMPT_B, _PATTERN_PROMPT_B],
}

# Section delimiter patterns for multi-response files
SECTION_DELIMITERS = [
    # Heading-style delimiters with LLM names
    r"^(?:resposta\s+(?:do|da|com)\s+)?(?:chatgpt|chat\s+gpt|gpt|claude|gemini)",
    r"^(?:resultado|saída|output)\s+(?:do|da|com)\s+(?:chatgpt|chat\s+gpt|gpt|claude|gemini)",
    # Simple LLM name as heading
    r"^(?:chatgpt|chat\s+gpt|gpt[\s\-]?4o?|claude|gemini)\s*[:—\-]?\s*$",
    # Numbered sections with LLM names
    r"^\d+[\.\)]\s*(?:chatgpt|chat\s+gpt|gpt|claude|gemini)",
]


@dataclass
class ProposalEntry:
    """A single proposal extracted from a .docx file."""
    participant: str        # e.g., "participant_1", "participant_2"
    llm: str               # normalized: "chatgpt", "claude", "gemini"
    prompt_type: str        # "prompt_a" or "prompt_b"
    text: str              # Full proposal text
    source_file: str       # Original .docx filename
    word_count: int = 0    # Computed word count
    section_detected: bool = True  # Whether the LLM section was auto-detected (vs whole file)

    def __post_init__(self) -> None:
        """Compute word count after init."""
        self.word_count = len(self.text.split())

    @property
    def entry_id(self) -> str:
        """Unique identifier for this entry."""
        return f"{self.participant}_{self.llm}_{self.prompt_type}"


def detect_llm_from_text(text: str) -> str | None:
    """Detect LLM name from a text string (filename or heading).

    Returns:
        Normalized LLM name or None.
    """
    text_lower = text.lower()
    for llm_name, patterns in LLM_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, text_lower):
                return llm_name
    return None


def detect_prompt_type(text: str) -> str | None:
    """Detect prompt type (A or B) from a text string.

    Returns:
        'prompt_a', 'prompt_b', or None.
    """
    text_lower = text.lower()
    # Check for explicit A/B markers
    if re.search(r"\bprompt[\s_\-]*b\b", text_lower) or re.search(r"\b_b\b", text_lower):
        return "prompt_b"
    if re.search(r"\bprompt[\s_\-]*a\b", text_lower) or re.search(r"\b_a\b", text_lower):
        return "prompt_a"
    # Fallback: look for isolated A or B near "prompt" or file boundaries
    if re.search(r"\b[Bb]\s*\.(?:docx|md|txt)$", text):
        return "prompt_b"
    if re.search(r"\b[Aa]\s*\.(?:docx|md|txt)$", text):
        return "prompt_a"
    # Last resort: any isolated A/B in the filename
    if re.search(r"[\s_\-]B[\s_\-\.]", text) or text.strip().upper().endswith(" B"):
        return "prompt_b"
    if re.search(r"[\s_\-]A[\s_\-\.]", text) or text.strip().upper().endswith(" A"):
        return "prompt_a"
    return None


def extract_text_from_docx(filepath: Path) -> str:
    """Extract full text from a .docx file, preserving paragraph structure.

    Args:
        filepath: Path to the .docx file.

    Returns:
        Full text content with paragraphs separated by newlines.
    """
    doc = Document(str(filepath))
    paragraphs: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            paragraphs.append(text)

    return "\n\n".join(paragraphs)


def extract_headings_and_text(filepath: Path) -> list[tuple[str, str, str | None]]:
    """Extract paragraphs with their heading level info.

    Returns:
        List of (text, style_name, heading_level_or_None).
        heading_level is the style name like 'Heading 1', or None for body text.
    """
    doc = Document(str(filepath))
    result: list[tuple[str, str, str | None]] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else "Normal"
        heading_level = style_name if "Heading" in style_name else None
        result.append((text, style_name, heading_level))

    return result


def _find_heading_sections(
    paragraphs_info: list[tuple[str, str, int | None]],
) -> list[tuple[str, int]]:
    """Strategy 1: find sections via heading-styled paragraphs with LLM names."""
    sections: list[tuple[str, int]] = []
    for idx, (text, _style, heading_level) in enumerate(paragraphs_info):
        llm = detect_llm_from_text(text)
        if llm is None:
            continue
        is_heading = heading_level is not None
        is_short = len(text.split()) <= 10
        is_delimiter = any(
            re.search(pat, text.strip(), re.IGNORECASE)
            for pat in SECTION_DELIMITERS
        )
        if is_heading or is_short or is_delimiter:
            sections.append((llm, idx))
    return sections


def _find_standalone_sections(
    paragraphs_info: list[tuple[str, str, int | None]],
) -> list[tuple[str, int]]:
    """Strategy 2: find sections via bold/standalone short LLM names."""
    sections: list[tuple[str, int]] = []
    for idx, (text, _style, _heading) in enumerate(paragraphs_info):
        text_stripped = text.strip().rstrip(":").rstrip("-").rstrip("—").strip()
        llm = detect_llm_from_text(text_stripped)
        if llm is not None and len(text_stripped.split()) <= 8:
            sections.append((llm, idx))
    return sections


def _build_section_texts(
    sections: list[tuple[str, int]],
    paragraphs_info: list[tuple[str, str, int | None]],
) -> list[tuple[str, str]]:
    """Build (llm_name, text) tuples from detected section boundaries."""
    result: list[tuple[str, str]] = []
    for i, (llm_name, start_idx) in enumerate(sections):
        end_idx = sections[i + 1][1] if i + 1 < len(sections) else len(paragraphs_info)
        content_start = start_idx + 1
        section_paragraphs = [
            paragraphs_info[j][0]
            for j in range(content_start, end_idx)
            if paragraphs_info[j][0].strip()
        ]
        section_text = "\n\n".join(section_paragraphs)
        if section_text.strip():
            result.append((llm_name, section_text))
    return result


def split_multi_response_document(filepath: Path) -> list[tuple[str, str]]:
    """Split a multi-response .docx into (llm_name, text) segments.

    Detects section boundaries by looking for:
    1. Heading-styled paragraphs containing LLM names
    2. Plain paragraphs matching section delimiter patterns

    Args:
        filepath: Path to the multi-response .docx file.

    Returns:
        List of (llm_name, section_text) tuples.
    """
    paragraphs_info = extract_headings_and_text(filepath)
    if not paragraphs_info:
        return []

    sections = _find_heading_sections(paragraphs_info)
    if len(sections) < 2:
        sections = _find_standalone_sections(paragraphs_info)

    if not sections:
        full_text = "\n\n".join(t for t, _, _ in paragraphs_info)
        return [("unknown", full_text)]

    return _build_section_texts(sections, paragraphs_info)


def parse_single_response_file(
    filepath: Path,
    participant: str,
    llm: str,
    prompt_type: str,
) -> ProposalEntry:
    """Parse a single-response .docx file into a ProposalEntry.

    Args:
        filepath: Path to the .docx file.
        participant: Participant name.
        llm: Normalized LLM name.
        prompt_type: 'prompt_a' or 'prompt_b'.

    Returns:
        ProposalEntry with extracted text.
    """
    text = extract_text_from_docx(filepath)

    return ProposalEntry(
        participant=participant,
        llm=llm,
        prompt_type=prompt_type,
        text=text,
        source_file=filepath.name,
        section_detected=True,
    )


def parse_multi_response_file(
    filepath: Path,
    participant: str,
    prompt_type: str,
) -> list[ProposalEntry]:
    """Parse a multi-response .docx file into multiple ProposalEntry objects.

    Args:
        filepath: Path to the multi-response .docx file.
        participant: Participant name.
        prompt_type: 'prompt_a' or 'prompt_b'.

    Returns:
        List of ProposalEntry objects, one per detected LLM section.
    """
    sections = split_multi_response_document(filepath)

    entries: list[ProposalEntry] = []
    for llm_name, section_text in sections:
        if llm_name == "unknown":
            logger.warning(
                "Could not detect LLM in multi-response file",
                file=filepath.name,
                participant=participant,
            )
            # Still include it for manual review
            llm_name = "unknown"

        entries.append(
            ProposalEntry(
                participant=participant,
                llm=llm_name,
                prompt_type=prompt_type,
                text=section_text,
                source_file=filepath.name,
                section_detected=llm_name != "unknown",
            )
        )

    return entries


def is_multi_response_file(filepath: Path, _participant: str = "") -> bool:
    """Determine if a file likely contains multiple LLM responses.

    Heuristic: if the filename does NOT contain an LLM name, it probably
    contains multiple responses (as with participants who named
    files just 'Prompt A.docx').

    Args:
        filepath: Path to the .docx file.
        _participant: Participant name (reserved for future use).

    Returns:
        True if the file likely contains multiple LLM responses.
    """
    llm_from_filename = detect_llm_from_text(filepath.name)
    return llm_from_filename is None


def _parse_single_docx(
    docx_file: Path,
    participant: str,
    all_entries: list[ProposalEntry],
) -> None:
    """Parse a single .docx file and append results to all_entries."""
    prompt_type = detect_prompt_type(docx_file.name)
    if prompt_type is None:
        logger.warning(
            "Could not detect prompt type from filename",
            file=docx_file.name,
            participant=participant,
        )
        prompt_type = "unknown"

    if is_multi_response_file(docx_file, participant):
        logger.info(
            "Multi-response file detected",
            file=docx_file.name,
            participant=participant,
        )
        entries = parse_multi_response_file(docx_file, participant, prompt_type)
        all_entries.extend(entries)
    else:
        llm = detect_llm_from_text(docx_file.name) or "unknown"
        if llm == "unknown":
            logger.warning(
                "Could not detect LLM from filename",
                file=docx_file.name,
            )
        entry = parse_single_response_file(docx_file, participant, llm, prompt_type)
        all_entries.append(entry)


def parse_proposals_directory(proposals_dir: Path) -> list[ProposalEntry]:
    """Parse all .docx proposals from the eval/proposals/ directory tree.

    Scans all participant subdirectories, detects file format (single vs.
    multi-response), extracts proposal text, and returns structured entries.

    Args:
        proposals_dir: Path to eval/proposals/ directory.

    Returns:
        List of ProposalEntry objects for all valid proposals found.
    """
    all_entries: list[ProposalEntry] = []
    errors: list[str] = []

    if not proposals_dir.exists():
        logger.error("Proposals directory not found", path=str(proposals_dir))
        return []

    for participant_dir in sorted(proposals_dir.iterdir()):
        if not participant_dir.is_dir():
            continue

        participant = participant_dir.name.lower()
        logger.info("Processing participant", participant=participant)

        docx_files = sorted(participant_dir.glob("*.docx"))
        if not docx_files:
            logger.warning("No .docx files found", participant=participant)
            continue

        for docx_file in docx_files:
            try:
                _parse_single_docx(docx_file, participant, all_entries)
                logger.info(
                    "Parsed file",
                    file=docx_file.name,
                    participant=participant,
                )
            except Exception as e:
                error_msg = f"Error parsing {docx_file.name} ({participant}): {e}"
                logger.error(error_msg)
                errors.append(error_msg)

    logger.info(
        "Parsing complete",
        total_entries=len(all_entries),
        total_errors=len(errors),
        participants=len({e.participant for e in all_entries}),
    )

    if errors:
        logger.warning("Parsing errors", errors=errors)

    return all_entries


def get_proposals_summary(entries: list[ProposalEntry]) -> dict:
    """Generate a summary table of all parsed proposals.

    Returns:
        Dict with statistics and a list of entry summaries.
    """
    summary = {
        "total_entries": len(entries),
        "participants": sorted({e.participant for e in entries}),
        "llms": sorted({e.llm for e in entries}),
        "prompt_types": sorted({e.prompt_type for e in entries}),
        "entries": [],
    }

    for entry in sorted(entries, key=lambda e: (e.participant, e.prompt_type, e.llm)):
        summary["entries"].append({
            "id": entry.entry_id,
            "participant": entry.participant,
            "llm": entry.llm,
            "prompt_type": entry.prompt_type,
            "word_count": entry.word_count,
            "source_file": entry.source_file,
            "section_detected": entry.section_detected,
        })

    # Coverage matrix
    matrix: dict[str, dict[str, list[str]]] = {}
    for entry in entries:
        if entry.participant not in matrix:
            matrix[entry.participant] = {}
        key = f"{entry.prompt_type}_{entry.llm}"
        matrix[entry.participant][key] = entry.source_file

    summary["coverage_matrix"] = matrix

    return summary


if __name__ == "__main__":
    """Quick test: parse all proposals and print summary."""
    import json

    proposals_dir = Path(__file__).parent / "proposals"
    entries = parse_proposals_directory(proposals_dir)
    summary = get_proposals_summary(entries)

    print(f"\n{'='*70}")
    print("  PROPOSAL PARSING SUMMARY")
    print(f"{'='*70}")
    print(f"\n  Total entries: {summary['total_entries']}")
    print(f"  Participants:  {', '.join(summary['participants'])}")
    print(f"  LLMs:          {', '.join(summary['llms'])}")
    print(f"  Prompt types:  {', '.join(summary['prompt_types'])}")
    print(f"\n{'='*70}")
    print(f"  {'ID':<40} {'Words':>6}  {'Source File'}")
    print(f"  {'-'*40} {'-'*6}  {'-'*30}")

    for e in summary["entries"]:
        detected = "Y" if e["section_detected"] else "?"
        print(f"  {e['id']:<40} {e['word_count']:>6}  {e['source_file']} {detected}")

    print(f"\n{'='*70}")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

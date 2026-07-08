import re

SECTION_PATTERN = re.compile(r"^R\.(\d+)$")
RULE_PATTERN = re.compile(r"^R\.(\d+)\.(\d+)$")


def parse_rules(pages: list[dict]) -> list[dict]:
    chunks = []

    current_section_number = ""
    current_section_title = ""
    current_rule = None
    current_lines = []

    # Section-level accumulator
    section_rules: list[dict] = []  # collects individual rule chunks for current section

    full_text = "\n".join(page["text"] for page in pages)
    lines = [line.strip() for line in full_text.splitlines()]

    def flush_rule():
        """Save the current individual rule chunk and add to section accumulator."""
        if current_rule and current_lines:
            text = " ".join(current_lines).strip()
            if len(text) > 20:
                chunk = {
                    "rule_number": current_rule["rule_number"],
                    "rule_title": current_rule["rule_title"],
                    "exact_text": text,
                }
                chunks.append(chunk)
                section_rules.append(chunk)

    def flush_section():
        """
        After all individual rules of a section are collected,
        create one big section-level chunk combining all of them.
        This allows broad questions like 'what are the admission rules'
        to retrieve the full section instead of just one sub-rule.
        """
        if len(section_rules) >= 2:
            combined = " | ".join(
                f"{r['rule_number']}: {r['exact_text']}" for r in section_rules
            )
            if len(combined) > 50:
                chunks.append({
                    "rule_number": current_section_number,
                    "rule_title": current_section_title,
                    "exact_text": combined,
                })

    i = 0
    while i < len(lines):
        line = lines[i]

        if not line:
            i += 1
            continue

        # SECTION HEADER (R.1, R.2 ...)
        if SECTION_PATTERN.match(line):
            # Flush last rule of previous section
            flush_rule()
            current_rule = None
            current_lines = []

            # Flush the section-level chunk for the previous section
            flush_section()
            section_rules.clear()

            # Start new section
            current_section_number = line

            # Next non-empty line is the section title
            j = i + 1
            while j < len(lines) and not lines[j]:
                j += 1
            if j < len(lines):
                current_section_title = lines[j]

            i += 1
            continue

        # RULE HEADER (R.1.1, R.1.2 ...)
        if RULE_PATTERN.match(line):
            flush_rule()
            current_rule = {
                "rule_number": line,
                "rule_title": current_section_title,
            }
            current_lines = []
            i += 1
            continue

        # COLLECT TEXT
        if current_rule:
            current_lines.append(line)

        i += 1

    # FINAL FLUSH — last rule and last section
    flush_rule()
    flush_section()

    return chunks
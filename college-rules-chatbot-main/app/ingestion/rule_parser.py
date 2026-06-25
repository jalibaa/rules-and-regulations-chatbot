import re

SECTION_PATTERN = re.compile(r"^R\.(\d+)$")
RULE_PATTERN = re.compile(r"^R\.(\d+)\.(\d+)$")


def parse_rules(pages: list[dict]) -> list[dict]:
    chunks = []

    current_section_title = ""
    current_rule = None
    current_lines = []

    full_text = "\n".join(page["text"] for page in pages)
    lines = [line.strip() for line in full_text.splitlines()]

    i = 0

    while i < len(lines):
        line = lines[i]

        if not line:
            i += 1
            continue

        # SECTION (R.1, R.2...)
        if SECTION_PATTERN.match(line):

            if current_rule and current_lines:
                text = " ".join(current_lines).strip()
                if len(text) > 20:
                    chunks.append({
                        "rule_number": current_rule["rule_number"],
                        "rule_title": current_rule["rule_title"],
                        "exact_text": text
                    })

            current_rule = None
            current_lines = []

            # next line is section title
            j = i + 1
            while j < len(lines) and not lines[j]:
                j += 1

            if j < len(lines):
                current_section_title = lines[j]

            i += 1
            continue

        # RULE HEADER (R.1.1 etc.)
        if RULE_PATTERN.match(line):

            if current_rule and current_lines:
                text = " ".join(current_lines).strip()
                if len(text) > 20:
                    chunks.append({
                        "rule_number": current_rule["rule_number"],
                        "rule_title": current_rule["rule_title"],
                        "exact_text": text
                    })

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

    # FINAL FLUSH
    if current_rule and current_lines:
        text = " ".join(current_lines).strip()
        if len(text) > 20:
            chunks.append({
                "rule_number": current_rule["rule_number"],
                "rule_title": current_rule["rule_title"],
                "exact_text": text
            })

    return chunks
from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import sys
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree as ET


DEFAULT_CHAPTER_PATTERN = (
    r"^\s*("
    r"第\s*[0-9零〇一二三四五六七八九十百千万两\d]+\s*[章节回卷部篇集话节]\s*.*"
    r"|chapter\s+\d+.*"
    r"|prologue.*"
    r"|epilogue.*"
    r"|preface.*"
    r"|appendix.*"
    r"|序章.*"
    r"|楔子.*"
    r"|引子.*"
    r"|正文.*"
    r"|终章.*"
    r"|尾声.*"
    r"|后记.*"
    r"|番外.*"
    r")\s*$"
)

DEFAULT_VOLUME_PATTERN = (
    r"^\s*("
    r"第\s*[0-9零〇一二三四五六七八九十百千万两\d]+\s*[卷部篇册季集]\s*.*"
    r"|[上中下终]\s*[卷部篇册]\s*.*"
    r"|vol(?:ume)?\s+\d+.*"
    r")\s*$"
)

IMAGE_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

DEFAULT_DIALOGUE_COLOR = "#08b94e"
DEFAULT_CHAPTER_IMAGE_SIZE = "35.1em"
DIALOGUE_PATTERN = re.compile(r'“[^”\n]+”|"[^"\n]+"|「[^」\n]+」|『[^』\n]+』|‘[^’\n]+’')
COLOR_VALUE_PATTERN = re.compile(
    r"^(#[0-9A-Fa-f]{3,8}|[A-Za-z][A-Za-z0-9_-]{0,31}|(?:rgb|rgba|hsl|hsla)\([0-9.,% \-]+\))$"
)
CSS_SIZE_PATTERN = re.compile(r"^\d+(?:\.\d+)?(?:px|em|rem|vw|vh|vmin|vmax|%)$")
VOLUME_NOTICE_PATTERN = re.compile(
    r"(敬请期待|待续|更新|卷终|全文完|(?:^|[\s（(])完(?:[\s。.!！）)]|$))"
)


@dataclass
class Chapter:
    index: int
    title: str
    paragraphs: list[str]
    file_name: str
    volume_title: str | None = None
    volume_index: int | None = None
    image_name: str | None = None
    image_href: str | None = None
    image_media_type: str | None = None
    image_source_path: Path | None = None


@dataclass
class EpubChapterRef:
    index: int
    path: str
    title: str
    volume_title: str | None = None
    volume_index: int | None = None


@dataclass
class TextMarkRule:
    text: str
    color: str | None
    bold: bool
    css_class: str


@dataclass
class RoleRule:
    role_id: str
    names: list[str]
    color: str
    bold: bool
    dialogue: bool
    name_class: str
    dialogue_class: str


@dataclass
class RoleMatchContext:
    name_trie: dict[str, object]
    speaker_candidates: list[tuple[str, RoleRule]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a plain text novel into an EPUB file, or update an existing EPUB."
    )
    parser.add_argument("input", help="Path to the source .txt or .epub file")
    parser.add_argument(
        "-o",
        "--output",
        help=(
            "Output .epub path. For .txt input, defaults to the input filename with an .epub "
            "extension. For .epub input, omit this to update the original filename with an "
            "automatic *_pre_TIMESTAMP backup."
        ),
    )
    parser.add_argument(
        "--title",
        help="Book title. Defaults to the input filename without extension.",
    )
    parser.add_argument(
        "--author",
        help="Book author name. Defaults to 'Unknown' when converting from .txt.",
    )
    parser.add_argument(
        "--language",
        help="Book language metadata. Defaults to zh-CN when converting from .txt.",
    )
    parser.add_argument(
        "--encoding",
        help="Force a text encoding such as utf-8 or gb18030.",
    )
    parser.add_argument(
        "--cover",
        help="Optional cover image path (.jpg, .png, .webp, .gif).",
    )
    parser.add_argument(
        "--chapter-image-dir",
        help=(
            "Optional directory of per-chapter images. Match files by chapter order "
            "using names like 001.jpg, 1.png, chapter_001.webp, or chapter-1.jpg."
        ),
    )
    parser.add_argument(
        "--chapter-image",
        help="Optional single chapter image reused by all chapters.",
    )
    parser.add_argument(
        "--chapter-image-size",
        help=(
            "Displayed chapter image size, such as 320px, 24em, or 90vw. "
            f"Defaults to {DEFAULT_CHAPTER_IMAGE_SIZE} when converting from .txt."
        ),
    )
    parser.add_argument(
        "--volume-image-dir",
        help=(
            "Optional directory of per-volume images. Match files by volume order "
            "using names like 001.jpg, volume_001.png, vol-1.webp, or the exact volume title."
        ),
    )
    parser.add_argument(
        "--dialogue-color",
        help=(
            "Highlight color used for detected dialogue inside quotes. "
            f"Defaults to {DEFAULT_DIALOGUE_COLOR} when converting from .txt."
        ),
    )
    parser.add_argument(
        "--mark-text",
        action="append",
        help=(
            "Highlight specific text globally. Can be repeated. "
            "Format: text|color|bold, such as \"Hero|#FFD166|bold\". "
            "Use normal instead of bold to keep normal weight."
        ),
    )
    parser.add_argument(
        "--clear-mark-text",
        action="store_true",
        help=(
            "Clear existing --mark-text rules when updating an EPUB. "
            "If used with --mark-text, old rules are cleared before the new ones are applied."
        ),
    )
    parser.add_argument(
        "--role-config",
        help=(
            "JSON role config generated or edited from role_tools.py. "
            "It highlights role names and colors clearly attributed dialogue."
        ),
    )
    parser.add_argument(
        "--chapter-pattern",
        default=DEFAULT_CHAPTER_PATTERN,
        help="Custom regex used to recognize chapter title lines.",
    )
    parser.add_argument(
        "--volume-pattern",
        default=DEFAULT_VOLUME_PATTERN,
        help="Custom regex used to recognize volume title lines.",
    )
    parser.add_argument(
        "--max-title-length",
        type=int,
        default=80,
        help="Ignore chapter title candidates longer than this many characters.",
    )
    parser.add_argument(
        "--no-split",
        action="store_true",
        help="Do not split chapters. Store the full text as a single chapter.",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help=(
            "When input is an .epub file, update the original filename. "
            "This is now the default when --output is not provided."
        ),
    )
    return parser.parse_args()


def detect_encoding(raw_bytes: bytes, preferred: str | None) -> tuple[str, str]:
    if preferred:
        return raw_bytes.decode(preferred), preferred

    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return raw_bytes.decode("utf-8-sig"), "utf-8-sig"
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        return raw_bytes.decode("utf-16"), "utf-16"

    candidates = ["utf-8", "gb18030", "big5", "utf-16"]
    for encoding in candidates:
        try:
            return raw_bytes.decode(encoding), encoding
        except UnicodeDecodeError:
            continue

    return raw_bytes.decode("utf-8", errors="replace"), "utf-8-replace"


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")


def clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip())


def is_chapter_title(line: str, chapter_re: re.Pattern[str], max_length: int) -> bool:
    candidate = clean_line(line)
    if not candidate:
        return False
    if len(candidate) > max_length:
        return False
    return bool(chapter_re.match(candidate))


def is_volume_title(
    line: str,
    volume_re: re.Pattern[str],
    chapter_re: re.Pattern[str],
    max_length: int,
) -> bool:
    candidate = clean_line(line)
    if not candidate:
        return False
    if len(candidate) > max_length:
        return False
    if not volume_re.match(candidate):
        return False
    combined_units = ("章", "节", "回", "话")
    if any(unit in candidate for unit in combined_units) and chapter_re.match(candidate):
        return False
    return True


def is_volume_notice(line: str) -> bool:
    return bool(VOLUME_NOTICE_PATTERN.search(clean_line(line)))


def normalize_key(value: str) -> str:
    return re.sub(r"\s+", "", value.strip().lower())


def sanitize_file_stem(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", value.strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:80] or "image"


def extract_inline_volume_title(title: str) -> str | None:
    match = re.search(
        r"(第\s*[0-9零〇一二三四五六七八九十百千万两\d]+\s*[卷部篇册季集])",
        title,
        re.IGNORECASE,
    )
    if match:
        return clean_line(match.group(1))
    return None


def build_chapters(
    text: str,
    chapter_pattern: str,
    volume_pattern: str,
    max_title_length: int,
    no_split: bool,
) -> list[Chapter]:
    normalized = normalize_text(text)
    lines = normalized.split("\n")

    if no_split:
        paragraphs = [line.strip() for line in lines if line.strip()]
        return [Chapter(index=1, title="Text", paragraphs=paragraphs, file_name="chapter_001.xhtml")]

    chapter_re = re.compile(chapter_pattern, re.IGNORECASE)
    volume_re = re.compile(volume_pattern, re.IGNORECASE)
    chapters: list[Chapter] = []
    intro_paragraphs: list[str] = []
    current_title: str | None = None
    current_paragraphs: list[str] = []
    current_volume_title: str | None = None
    current_volume_index: int | None = None
    known_volumes: dict[str, int] = {}

    def ensure_volume(title: str | None) -> int | None:
        if not title:
            return None
        key = normalize_key(title)
        if key not in known_volumes:
            known_volumes[key] = len(known_volumes) + 1
        return known_volumes[key]

    def backfill_previous_unvolumed_chapters(title: str | None) -> int | None:
        volume_index = ensure_volume(title)
        if not title or volume_index is None:
            return volume_index
        for chapter in reversed(chapters):
            if chapter.volume_title:
                break
            chapter.volume_title = title
            chapter.volume_index = volume_index
        return volume_index

    def add_chapter(title: str, paragraphs: list[str]) -> None:
        nonlocal chapters
        cleaned = [line.strip() for line in paragraphs if line.strip()]
        if not title and not cleaned:
            return
        inline_volume_title = extract_inline_volume_title(title)
        volume_title = inline_volume_title or current_volume_title
        if inline_volume_title and current_volume_title is None:
            volume_index = backfill_previous_unvolumed_chapters(inline_volume_title)
        else:
            volume_index = ensure_volume(volume_title) if volume_title else current_volume_index
        chapter_index = len(chapters) + 1
        file_name = f"chapter_{chapter_index:03d}.xhtml"
        chapters.append(
            Chapter(
                index=chapter_index,
                title=title,
                paragraphs=cleaned,
                file_name=file_name,
                volume_title=volume_title,
                volume_index=volume_index,
            )
        )

    for raw_line in lines:
        if not raw_line.strip():
            continue

        if is_volume_title(raw_line, volume_re, chapter_re, max_title_length):
            if is_volume_notice(raw_line):
                if current_title is not None:
                    add_chapter(current_title, current_paragraphs)
                    current_title = None
                    current_paragraphs = []
                backfill_previous_unvolumed_chapters(extract_inline_volume_title(raw_line))
                continue

            if current_title is not None:
                add_chapter(current_title, current_paragraphs)
                current_title = None
                current_paragraphs = []
            current_volume_title = clean_line(raw_line)
            current_volume_index = ensure_volume(current_volume_title)
            continue

        if is_chapter_title(raw_line, chapter_re, max_title_length):
            if current_title is None:
                if intro_paragraphs:
                    add_chapter("Intro", intro_paragraphs)
                    intro_paragraphs = []
            else:
                add_chapter(current_title, current_paragraphs)
                current_paragraphs = []

            current_title = clean_line(raw_line)
            inline_volume_title = extract_inline_volume_title(current_title)
            if inline_volume_title:
                if current_volume_title is None:
                    current_volume_index = backfill_previous_unvolumed_chapters(inline_volume_title)
                else:
                    current_volume_index = ensure_volume(inline_volume_title)
                current_volume_title = inline_volume_title
            continue

        if current_title is None:
            intro_paragraphs.append(raw_line)
        else:
            current_paragraphs.append(raw_line)

    if current_title is None:
        add_chapter("Text", intro_paragraphs)
    else:
        add_chapter(current_title, current_paragraphs)

    if not chapters:
        chapters.append(Chapter(index=1, title="Text", paragraphs=[], file_name="chapter_001.xhtml"))

    return chapters


def xml_escape(value: str) -> str:
    return html.escape(value, quote=True)


def escape_text(value: str) -> str:
    return html.escape(value, quote=False)


def validate_color_value(color: str) -> str:
    candidate = color.strip()
    if not COLOR_VALUE_PATTERN.match(candidate):
        raise ValueError(
            "Unsupported dialogue color format. Use values like #08b94e, #fff, rgb(255,0,0), or floralwhite."
        )
    return candidate


def validate_css_size(size: str) -> str:
    candidate = size.strip()
    if not CSS_SIZE_PATTERN.match(candidate):
        raise ValueError("Unsupported chapter image size. Use values like 320px, 24em, 90vw, or 80%.")
    return candidate


def parse_bool_value(value: object, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    candidate = str(value).strip().lower()
    if candidate in {"true", "yes", "y", "1", "on", "是", "加粗"}:
        return True
    if candidate in {"false", "no", "n", "0", "off", "否", "不加粗"}:
        return False
    return default


def sanitize_css_identifier(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", value.strip())
    cleaned = cleaned.strip("-_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = fallback
    return cleaned


def load_role_config(config_path: Path | None) -> list[RoleRule] | None:
    if config_path is None:
        return None
    if not config_path.exists():
        raise FileNotFoundError(f"Role config not found: {config_path}")

    data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    raw_roles = data.get("roles", data) if isinstance(data, dict) else data
    if not isinstance(raw_roles, list):
        raise ValueError("Role config must be a JSON object with a roles list, or a roles list.")

    roles: list[RoleRule] = []
    seen_names: set[str] = set()
    for index, item in enumerate(raw_roles, start=1):
        if not isinstance(item, dict):
            continue
        if parse_bool_value(item.get("enabled"), True) is False:
            continue

        raw_names = item.get("names") or item.get("aliases") or item.get("name")
        if isinstance(raw_names, str):
            names = [raw_names]
        elif isinstance(raw_names, list):
            names = [str(name).strip() for name in raw_names if str(name).strip()]
        else:
            names = []
        names = [name for name in dict.fromkeys(names) if name not in seen_names]
        if not names:
            continue
        seen_names.update(names)

        raw_color = item.get("color") or item.get("name_color") or item.get("dialogue_color")
        if not raw_color:
            raise ValueError(f"Role config item {index} is missing color.")
        color = validate_color_value(str(raw_color))
        role_id = sanitize_css_identifier(str(item.get("id") or names[0]), f"role-{index:03d}")
        roles.append(
            RoleRule(
                role_id=role_id,
                names=names,
                color=color,
                bold=parse_bool_value(item.get("bold"), False),
                dialogue=parse_bool_value(item.get("dialogue"), True),
                name_class=f"role-name-{index:03d}",
                dialogue_class=f"role-dialogue-{index:03d}",
            )
        )
    return roles


def build_role_css(role_rules: list[RoleRule]) -> str:
    rules: list[str] = []
    for rule in role_rules:
        name_declarations = [f"  color: {rule.color};"]
        if rule.bold:
            name_declarations.append("  font-weight: 700;")
        rules.append(
            f".{rule.name_class} {{\n{chr(10).join(name_declarations)}\n}}"
        )
        if rule.dialogue:
            rules.append(
                f".{rule.dialogue_class} {{\n  color: {rule.color};\n}}"
            )
    return "\n\n".join(rules)


def remove_role_css_rules(css: str) -> str:
    return re.sub(
        r"\.(?:role-name|role-dialogue)-[A-Za-z0-9_-]+\s*\{[^}]*\}\s*",
        "",
        css,
        flags=re.DOTALL,
    ).strip()


def role_name_target_pattern(role_rules: list[RoleRule]) -> re.Pattern[str] | None:
    names = [escape_text(name) for rule in role_rules for name in rule.names]
    names = sorted(set(names), key=len, reverse=True)
    if not names:
        return None
    return re.compile("|".join(re.escape(name) for name in names))


def role_name_lookup(role_rules: list[RoleRule]) -> dict[str, RoleRule]:
    lookup: dict[str, RoleRule] = {}
    for rule in role_rules:
        for name in rule.names:
            lookup[escape_text(name)] = rule
    return lookup


ROLE_TRIE_RULE_KEY = ""


def role_name_trie(role_rules: list[RoleRule]) -> dict[str, object]:
    trie: dict[str, object] = {}
    for rule in role_rules:
        for name in rule.names:
            escaped_name = escape_text(name)
            node = trie
            for char in escaped_name:
                node = node.setdefault(char, {})
            node[ROLE_TRIE_RULE_KEY] = rule
    return trie


def build_role_match_context(role_rules: list[RoleRule] | None) -> RoleMatchContext | None:
    if not role_rules:
        return None
    return RoleMatchContext(
        name_trie=role_name_trie(role_rules),
        speaker_candidates=sorted(
            ((name, rule) for rule in role_rules for name in rule.names if rule.dialogue),
            key=lambda item: len(item[0]),
            reverse=True,
        ),
    )


def apply_role_names_to_html_text_nodes(fragment: str, role_context: RoleMatchContext | None) -> str:
    if not role_context or not role_context.name_trie:
        return fragment

    parts = re.split(r"(<[^>]+>)", fragment)
    marked: list[str] = []
    for part in parts:
        if not part or part.startswith("<"):
            marked.append(part)
            continue
        marked.append(replace_role_names_with_trie(part, role_context.name_trie))
    return "".join(marked)


def replace_role_names_with_trie(text: str, trie: dict[str, object]) -> str:
    result: list[str] = []
    index = 0
    while index < len(text):
        node = trie
        cursor = index
        matched_rule: RoleRule | None = None
        matched_end = index
        while cursor < len(text):
            next_node = node.get(text[cursor])
            if not isinstance(next_node, dict):
                break
            node = next_node
            cursor += 1
            rule = node.get(ROLE_TRIE_RULE_KEY)
            if isinstance(rule, RoleRule):
                matched_rule = rule
                matched_end = cursor
        if matched_rule:
            matched_text = text[index:matched_end]
            result.append(f'<span class="role-name {matched_rule.name_class}">{matched_text}</span>')
            index = matched_end
        else:
            result.append(text[index])
            index += 1
    return "".join(result)


SPEECH_VERBS = (
    "说道|说|道|问道|问|答道|答|笑道|冷笑道|轻声道|低声道|柔声道|沉声道|"
    "喝道|喊道|叫道|怒道|骂道|叹道|喃喃道|开口道|开口|回应道|回道"
)
QUOTE_BOUNDARY_CHARS = "“”\"「」『』‘’\n"


def find_dialogue_speaker_role(
    paragraph: str,
    quote_start: int,
    quote_end: int,
    role_context: RoleMatchContext | None,
) -> RoleRule | None:
    if not role_context:
        return None
    candidates = role_context.speaker_candidates
    before = paragraph[max(0, quote_start - 48):quote_start]
    after = paragraph[quote_end:quote_end + 48]
    gap = rf"[^{re.escape(QUOTE_BOUNDARY_CHARS)}]{{0,18}}"

    before_segment = re.split(r"[。！？!?；;\n]", before)[-1].strip(" ：:，,")
    if re.search(rf"(?:{SPEECH_VERBS})[：:，,\s]*$", before_segment):
        comma_tail = re.split(r"[，,]", before_segment)[-1]
        for name, rule in candidates:
            name_index = comma_tail.find(name)
            if name_index < 0:
                continue
            tail_after_name = comma_tail[name_index + len(name):]
            if len(tail_after_name) <= 24 and re.search(rf"^{gap}(?:{SPEECH_VERBS})[：:，,\s]*$", tail_after_name):
                return rule

        occurrences: list[tuple[int, int, RoleRule]] = []
        for name, rule in candidates:
            index = before_segment.find(name)
            if index >= 0:
                occurrences.append((index, -len(name), rule))
        if occurrences:
            return sorted(occurrences)[0][2]

    after_segment = re.split(r"[。！？!?；;\n]", after, maxsplit=1)[0]
    after_start = after_segment.lstrip("。！？!?，, \t")
    for name, rule in candidates:
        if not after_start.startswith(name):
            continue
        tail_after_name = after_start[len(name):]
        if len(tail_after_name) <= 24 and re.match(rf"^{gap}(?:{SPEECH_VERBS})", tail_after_name):
            return rule
    return None


def parse_text_mark_bold(value: str) -> bool:
    candidate = value.strip().lower()
    if candidate in {"bold", "true", "yes", "y", "1", "加粗"}:
        return True
    if candidate in {"normal", "false", "no", "n", "0", "regular", "不加粗"}:
        return False
    raise ValueError("Unsupported mark text weight. Use bold or normal.")


def make_text_mark_rules(pending_rules: list[tuple[str, str | None, bool]]) -> list[TextMarkRule]:
    return [
        TextMarkRule(
            text=text,
            color=color,
            bold=bold,
            css_class=f"text-mark-{index:03d}",
        )
        for index, (text, color, bold) in enumerate(pending_rules, start=1)
    ]


def parse_text_mark_rules(raw_rules: list[str] | None) -> list[TextMarkRule] | None:
    if not raw_rules:
        return None

    pending_rules: list[tuple[str, str | None, bool]] = []
    rule_positions: dict[str, int] = {}
    for raw_rule in raw_rules:
        parts = [part.strip() for part in raw_rule.split("|")]
        if len(parts) > 3:
            raise ValueError('Unsupported mark text format. Use "text|color|bold".')

        text = parts[0] if parts else ""
        if not text:
            raise ValueError("Mark text cannot be empty.")

        color = validate_color_value(parts[1]) if len(parts) >= 2 and parts[1] else None
        bold = parse_text_mark_bold(parts[2]) if len(parts) >= 3 and parts[2] else True
        if not color and not bold:
            raise ValueError("Mark text must set a color, bold, or both.")

        if text in rule_positions:
            pending_rules[rule_positions[text]] = (text, color, bold)
        else:
            rule_positions[text] = len(pending_rules)
            pending_rules.append((text, color, bold))

    return make_text_mark_rules(pending_rules)


def merge_text_mark_rules(
    existing_rules: list[TextMarkRule],
    new_rules: list[TextMarkRule],
) -> list[TextMarkRule]:
    pending_rules = [(rule.text, rule.color, rule.bold) for rule in existing_rules]
    rule_positions = {text: index for index, (text, _, _) in enumerate(pending_rules)}
    for rule in new_rules:
        item = (rule.text, rule.color, rule.bold)
        if rule.text in rule_positions:
            pending_rules[rule_positions[rule.text]] = item
        else:
            rule_positions[rule.text] = len(pending_rules)
            pending_rules.append(item)
    return make_text_mark_rules(pending_rules)


def build_text_mark_css(text_mark_rules: list[TextMarkRule]) -> str:
    rules: list[str] = []
    for rule in text_mark_rules:
        declarations: list[str] = []
        if rule.color:
            declarations.append(f"  color: {rule.color};")
        if rule.bold:
            declarations.append("  font-weight: 700;")
        if not declarations:
            continue
        color_meta = quote(rule.color, safe="") if rule.color else "-"
        rules.append(
            f"/* txt-to-epub-text-mark class={rule.css_class} "
            f"text={quote(rule.text, safe='')} color={color_meta} "
            f"bold={1 if rule.bold else 0} */\n"
            f".{rule.css_class} {{\n{chr(10).join(declarations)}\n}}"
        )
    return "\n\n".join(rules)


def text_mark_target_pattern(text_mark_rules: list[TextMarkRule]) -> re.Pattern[str] | None:
    escaped_targets = [escape_text(rule.text) for rule in text_mark_rules]
    escaped_targets = sorted(set(escaped_targets), key=len, reverse=True)
    if not escaped_targets:
        return None
    return re.compile("|".join(re.escape(target) for target in escaped_targets))


def apply_text_marks_to_html_text_nodes(fragment: str, text_mark_rules: list[TextMarkRule]) -> str:
    if not text_mark_rules:
        return fragment

    target_to_rule = {escape_text(rule.text): rule for rule in text_mark_rules}
    pattern = text_mark_target_pattern(text_mark_rules)
    if not pattern:
        return fragment

    parts = re.split(r"(<[^>]+>)", fragment)
    marked: list[str] = []
    for part in parts:
        if not part or part.startswith("<"):
            marked.append(part)
            continue

        def replace_text(match: re.Match[str]) -> str:
            rule = target_to_rule[match.group(0)]
            return f'<span class="text-mark {rule.css_class}">{match.group(0)}</span>'

        marked.append(pattern.sub(replace_text, part))
    return "".join(marked)


def highlight_dialogue_text(
    paragraph: str,
    text_mark_rules: list[TextMarkRule] | None = None,
    role_context: RoleMatchContext | None = None,
    apply_role_names: bool = True,
) -> str:
    parts: list[str] = []
    last_index = 0
    for match in DIALOGUE_PATTERN.finditer(paragraph):
        start, end = match.span()
        parts.append(escape_text(paragraph[last_index:start]))
        speaker_role = find_dialogue_speaker_role(paragraph, start, end, role_context)
        if speaker_role:
            span_class = f"role-dialogue {speaker_role.dialogue_class}"
        else:
            span_class = "dialogue-text"
        parts.append(f'<span class="{span_class}">{escape_text(match.group(0))}</span>')
        last_index = end
    parts.append(escape_text(paragraph[last_index:]))
    highlighted = "".join(parts)
    if text_mark_rules:
        highlighted = apply_text_marks_to_html_text_nodes(highlighted, text_mark_rules)
    if apply_role_names and role_context:
        highlighted = apply_role_names_to_html_text_nodes(highlighted, role_context)
    return highlighted


def paragraphs_to_html(
    paragraphs: list[str],
    text_mark_rules: list[TextMarkRule] | None = None,
    role_rules: list[RoleRule] | None = None,
) -> str:
    if not paragraphs:
        return "<p></p>"
    role_context = build_role_match_context(role_rules)
    return "\n".join(
        f"<p>{highlight_dialogue_text(paragraph, text_mark_rules, role_context)}</p>"
        for paragraph in paragraphs
    )


def build_chapter_xhtml(
    chapter: Chapter,
    language: str,
    text_mark_rules: list[TextMarkRule] | None = None,
    role_rules: list[RoleRule] | None = None,
) -> str:
    title = xml_escape(chapter.title)
    body = paragraphs_to_html(chapter.paragraphs, text_mark_rules, role_rules)
    chapter_image = ""
    if chapter.image_href:
        chapter_image = (
            '    <div class="chapter-image">'
            f'<img src="{xml_escape(chapter.image_href)}" alt="{title} illustration"/>'
            "</div>\n"
        )
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{xml_escape(language)}">
  <head>
    <title>{title}</title>
    <link rel="stylesheet" type="text/css" href="../styles/book.css"/>
  </head>
  <body>
{chapter_image}    <h1>{title}</h1>
    {body}
  </body>
</html>
"""


def build_cover_xhtml(title: str, language: str, image_href: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{xml_escape(language)}">
  <head>
    <title>{xml_escape(title)} - Cover</title>
    <link rel="stylesheet" type="text/css" href="../styles/book.css"/>
  </head>
  <body class="cover-page">
    <div class="cover-wrapper">
      <img src="{xml_escape(image_href)}" alt="Cover image"/>
    </div>
  </body>
</html>
"""


def build_nav_xhtml(chapters: list[Chapter], book_title: str, has_cover: bool) -> str:
    items: list[str] = []
    if has_cover:
        items.append('<li><a href="text/cover.xhtml">Cover</a></li>')

    index = 0
    while index < len(chapters):
        chapter = chapters[index]
        if not chapter.volume_title:
            items.append(
                f'<li><a href="text/{xml_escape(chapter.file_name)}">{xml_escape(chapter.title)}</a></li>'
            )
            index += 1
            continue

        volume_title = chapter.volume_title
        volume_chapters: list[Chapter] = []
        while index < len(chapters) and chapters[index].volume_title == volume_title:
            volume_chapters.append(chapters[index])
            index += 1

        child_items = "\n            ".join(
            f'<li><a href="text/{xml_escape(item.file_name)}">{xml_escape(item.title)}</a></li>'
            for item in volume_chapters
        )
        items.append(
            f'<li><a href="text/{xml_escape(volume_chapters[0].file_name)}">{xml_escape(volume_title)}</a>'
            f"\n          <ol>\n            {child_items}\n          </ol>\n        </li>"
        )

    items_html = "\n        ".join(items)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
  <head>
    <title>{xml_escape(book_title)} - Table of Contents</title>
  </head>
  <body>
    <nav epub:type="toc" id="toc">
      <h1>{xml_escape(book_title)}</h1>
      <ol>
        {items_html}
      </ol>
    </nav>
  </body>
</html>
"""


def build_chapter_nav_point(chapter: Chapter, play_order: int, indent: str = "    ") -> str:
    return f"""{indent}<navPoint id="navPoint-{play_order}" playOrder="{play_order}">
{indent}  <navLabel><text>{xml_escape(chapter.title)}</text></navLabel>
{indent}  <content src="text/{xml_escape(chapter.file_name)}"/>
{indent}</navPoint>"""


def build_toc_ncx(chapters: list[Chapter], book_title: str, book_id: str, has_cover: bool) -> str:
    nav_points: list[str] = []
    play_order = 1

    if has_cover:
        nav_points.append(
            f"""    <navPoint id="navPoint-{play_order}" playOrder="{play_order}">
      <navLabel><text>Cover</text></navLabel>
      <content src="text/cover.xhtml"/>
    </navPoint>"""
        )
        play_order += 1

    index = 0
    while index < len(chapters):
        chapter = chapters[index]
        if not chapter.volume_title:
            nav_points.append(build_chapter_nav_point(chapter, play_order))
            play_order += 1
            index += 1
            continue

        volume_title = chapter.volume_title
        volume_chapters: list[Chapter] = []
        while index < len(chapters) and chapters[index].volume_title == volume_title:
            volume_chapters.append(chapters[index])
            index += 1

        volume_play_order = play_order
        play_order += 1
        child_points: list[str] = []
        for item in volume_chapters:
            child_points.append(build_chapter_nav_point(item, play_order, "      "))
            play_order += 1
        nav_points.append(
            f"""    <navPoint id="navPoint-{volume_play_order}" playOrder="{volume_play_order}">
      <navLabel><text>{xml_escape(volume_title)}</text></navLabel>
      <content src="text/{xml_escape(volume_chapters[0].file_name)}"/>
{chr(10).join(child_points)}
    </navPoint>"""
        )

    nav_map = "\n".join(nav_points)
    toc_depth = 2 if any(chapter.volume_title for chapter in chapters) else 1
    return f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="urn:uuid:{xml_escape(book_id)}"/>
    <meta name="dtb:depth" content="{toc_depth}"/>
    <meta name="dtb:totalPageCount" content="0"/>
    <meta name="dtb:maxPageNumber" content="0"/>
  </head>
  <docTitle>
    <text>{xml_escape(book_title)}</text>
  </docTitle>
  <navMap>
{nav_map}
  </navMap>
</ncx>
"""


def build_content_opf(
    chapters: list[Chapter],
    title: str,
    author: str,
    language: str,
    book_id: str,
    modified: str,
    cover_suffix: str | None,
) -> str:
    manifest_items = [
        '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="css" href="styles/book.css" media-type="text/css"/>',
    ]
    spine_items: list[str] = []
    extra_metadata: list[str] = []

    if cover_suffix:
        media_type = IMAGE_MEDIA_TYPES[cover_suffix]
        manifest_items.append(
            f'    <item id="cover-image" href="images/cover{cover_suffix}" media-type="{media_type}" properties="cover-image"/>'
        )
        manifest_items.append(
            '    <item id="cover-page" href="text/cover.xhtml" media-type="application/xhtml+xml"/>'
        )
        spine_items.append('    <itemref idref="cover-page"/>')
        extra_metadata.append('    <meta name="cover" content="cover-image"/>')

    seen_image_names: set[str] = set()

    for index, chapter in enumerate(chapters, start=1):
        item_id = f"chapter-{index}"
        manifest_items.append(
            f'    <item id="{item_id}" href="text/{chapter.file_name}" media-type="application/xhtml+xml"/>'
        )
        if (
            chapter.image_name
            and chapter.image_media_type
            and chapter.image_name not in seen_image_names
        ):
            seen_image_names.add(chapter.image_name)
            manifest_items.append(
                f'    <item id="chapter-image-{len(seen_image_names)}" href="images/{chapter.image_name}" media-type="{chapter.image_media_type}"/>'
            )
        spine_items.append(f'    <itemref idref="{item_id}"/>')

    metadata = [
        f'    <dc:identifier id="bookid">urn:uuid:{xml_escape(book_id)}</dc:identifier>',
        f"    <dc:title>{xml_escape(title)}</dc:title>",
        f"    <dc:language>{xml_escape(language)}</dc:language>",
        f"    <dc:creator>{xml_escape(author)}</dc:creator>",
        f"    <meta property=\"dcterms:modified\">{xml_escape(modified)}</meta>",
    ]
    metadata.extend(extra_metadata)

    manifest = "\n".join(manifest_items)
    spine = "\n".join(spine_items)
    metadata_xml = "\n".join(metadata)

    return f"""<?xml version="1.0" encoding="utf-8"?>
<package version="3.0" unique-identifier="bookid" xmlns="http://www.idpf.org/2007/opf" xml:lang="{xml_escape(language)}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
{metadata_xml}
  </metadata>
  <manifest>
{manifest}
  </manifest>
  <spine toc="ncx">
{spine}
  </spine>
</package>
"""


def build_container_xml() -> str:
    return """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""


def build_css(
    dialogue_color: str,
    chapter_image_size: str,
    text_mark_rules: list[TextMarkRule] | None = None,
    role_rules: list[RoleRule] | None = None,
) -> str:
    text_mark_css = build_text_mark_css(text_mark_rules or [])
    if text_mark_css:
        text_mark_css = f"\n\n{text_mark_css}"
    role_css = build_role_css(role_rules or [])
    if role_css:
        role_css = f"\n\n{role_css}"

    return f"""body {{
  font-family: serif;
  line-height: 1.8;
  margin: 5%;
}}

h1 {{
  font-size: 1.5em;
  margin: 0 0 1.2em;
  text-align: center;
}}

p {{
  margin: 0 0 0.9em;
  text-indent: 2em;
}}

.cover-page {{
  margin: 0;
}}

.cover-wrapper {{
  align-items: center;
  display: flex;
  justify-content: center;
  min-height: 100vh;
}}

.cover-wrapper img {{
  display: block;
  height: auto;
  max-height: 100vh;
  max-width: 100%;
}}

.chapter-image {{
  margin: 0 auto 0.9em;
  text-align: center;
}}

.chapter-image img {{
  display: block;
  height: auto;
  margin: 0 auto;
  max-width: 100%;
  object-fit: cover;
  width: {chapter_image_size};
}}

.dialogue-text {{
  color: {dialogue_color};
}}{text_mark_css}{role_css}
"""


def require_supported_image(path: Path, label: str) -> None:
    suffix = path.suffix.lower()
    if suffix not in IMAGE_MEDIA_TYPES:
        supported = ", ".join(sorted(IMAGE_MEDIA_TYPES))
        raise ValueError(f"Unsupported {label} format: {suffix}. Supported: {supported}")


def find_indexed_image(image_dir: Path, index: int, prefixes: list[str]) -> Path | None:
    candidates: list[str] = []
    base_numbers = [
        f"{index}",
        f"{index:02d}",
        f"{index:03d}",
    ]
    for prefix in prefixes:
        for number in base_numbers:
            for suffix in IMAGE_MEDIA_TYPES:
                candidates.append(f"{prefix}{number}{suffix}")

    for candidate in candidates:
        path = image_dir / candidate
        if path.exists() and path.is_file():
            return path

    return None


def find_volume_image(image_dir: Path, volume_index: int, volume_title: str | None) -> Path | None:
    title_candidates: list[str] = []
    if volume_title:
        title_candidates.extend([volume_title, sanitize_file_stem(volume_title)])

    for title_candidate in title_candidates:
        for suffix in IMAGE_MEDIA_TYPES:
            path = image_dir / f"{title_candidate}{suffix}"
            if path.exists() and path.is_file():
                return path

    return find_indexed_image(image_dir, volume_index, ["", "volume_", "volume-", "vol_", "vol-"])


def assign_chapter_image(chapter: Chapter, source_path: Path, asset_stem: str) -> None:
    suffix = source_path.suffix.lower()
    media_type = IMAGE_MEDIA_TYPES.get(suffix)
    if not media_type:
        return

    target_name = f"{asset_stem}{suffix}"
    chapter.image_name = target_name
    chapter.image_href = f"../images/{target_name}"
    chapter.image_media_type = media_type
    chapter.image_source_path = source_path


def attach_chapter_images(
    chapters: list[Chapter],
    image_dir: Path | None,
    shared_image_path: Path | None,
    volume_image_dir: Path | None,
) -> None:
    if image_dir and (not image_dir.exists() or not image_dir.is_dir()):
        raise FileNotFoundError(f"Chapter image directory not found: {image_dir}")
    if volume_image_dir and (not volume_image_dir.exists() or not volume_image_dir.is_dir()):
        raise FileNotFoundError(f"Volume image directory not found: {volume_image_dir}")
    if shared_image_path and not shared_image_path.exists():
        raise FileNotFoundError(f"Chapter image not found: {shared_image_path}")
    if shared_image_path:
        require_supported_image(shared_image_path, "chapter image")

    for index, chapter in enumerate(chapters, start=1):
        if image_dir:
            image_path = find_indexed_image(image_dir, index, ["", "chapter_", "chapter-"])
            if image_path:
                assign_chapter_image(chapter, image_path, f"chapter_{index:03d}")
                continue

        if volume_image_dir and chapter.volume_index:
            image_path = find_volume_image(volume_image_dir, chapter.volume_index, chapter.volume_title)
            if image_path:
                assign_chapter_image(chapter, image_path, f"volume_{chapter.volume_index:03d}")
                continue

        if not shared_image_path:
            continue
        assign_chapter_image(chapter, shared_image_path, "chapter_shared")


def local_xml_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def zip_join(base_path: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_path), href))


def zip_relpath(target_path: str, from_path: str) -> str:
    return posixpath.relpath(target_path, posixpath.dirname(from_path))


def build_pre_update_backup_path(input_path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup_path = input_path.with_name(f"{input_path.stem}_pre_{timestamp}{input_path.suffix}")
    if not backup_path.exists():
        return backup_path

    counter = 2
    while True:
        candidate = input_path.with_name(
            f"{input_path.stem}_pre_{timestamp}_{counter}{input_path.suffix}"
        )
        if not candidate.exists():
            return candidate
        counter += 1


def get_epub_package_path(epub: zipfile.ZipFile) -> str:
    try:
        container = ET.fromstring(epub.read("META-INF/container.xml"))
        for element in container.iter():
            if local_xml_name(element.tag) == "rootfile" and element.attrib.get("full-path"):
                return element.attrib["full-path"]
    except Exception:
        pass

    if "OEBPS/content.opf" in epub.namelist():
        return "OEBPS/content.opf"
    if "content.opf" in epub.namelist():
        return "content.opf"
    raise ValueError("Could not find EPUB package file (content.opf).")


def get_manifest_and_spine(opf_text: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    root = ET.fromstring(opf_text.encode("utf-8"))
    manifest: dict[str, dict[str, str]] = {}
    spine: list[str] = []

    for element in root.iter():
        name = local_xml_name(element.tag)
        if name == "item" and element.attrib.get("id"):
            manifest[element.attrib["id"]] = dict(element.attrib)
        elif name == "itemref" and element.attrib.get("idref"):
            spine.append(element.attrib["idref"])

    return manifest, spine


def get_css_path(package_path: str, manifest: dict[str, dict[str, str]]) -> str:
    for item in manifest.values():
        if item.get("media-type") == "text/css" and item.get("href"):
            return zip_join(package_path, item["href"])
    return zip_join(package_path, "styles/book.css")


def get_cover_image_path(package_path: str, manifest: dict[str, dict[str, str]]) -> str | None:
    cover_item = get_cover_image_item(manifest)
    if cover_item:
        _, item = cover_item
        return zip_join(package_path, item.get("href", ""))
    return None


def get_cover_image_item(manifest: dict[str, dict[str, str]]) -> tuple[str, dict[str, str]] | None:
    for item_id, item in manifest.items():
        properties = item.get("properties", "")
        href = item.get("href", "")
        media_type = item.get("media-type", "")
        if (
            "cover-image" in properties.split()
            or item_id.lower() in {"cover", "cover-image", "cover_image"}
            or ("cover" in href.lower() and media_type.startswith("image/"))
        ):
            return item_id, item
    return None


def get_cover_page_path(package_path: str, manifest: dict[str, dict[str, str]]) -> str | None:
    for item_id, item in manifest.items():
        href = item.get("href", "")
        media_type = item.get("media-type", "")
        basename = posixpath.basename(href).lower()
        if media_type == "application/xhtml+xml" and (
            item_id.lower() in {"cover-page", "cover_page", "cover"}
            or basename.startswith("cover")
        ):
            return zip_join(package_path, href)
    return None


def get_chapter_paths(
    epub: zipfile.ZipFile,
    package_path: str,
    manifest: dict[str, dict[str, str]],
    spine: list[str],
) -> list[str]:
    chapter_paths: list[str] = []
    for idref in spine:
        item = manifest.get(idref)
        if not item:
            continue
        media_type = item.get("media-type", "")
        href = item.get("href", "")
        properties = item.get("properties", "")
        lower_id = idref.lower()
        lower_href = href.lower()
        if media_type != "application/xhtml+xml":
            continue
        if "nav" in properties.split():
            continue
        if "cover" in lower_id or posixpath.basename(lower_href).startswith("cover"):
            continue
        chapter_paths.append(zip_join(package_path, href))

    if chapter_paths:
        return [path for path in chapter_paths if path in epub.namelist()]

    fallback = [
        name
        for name in epub.namelist()
        if name.lower().endswith((".xhtml", ".html")) and "/chapter_" in name.lower()
    ]
    return sorted(fallback)


def strip_html_tags(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def get_xhtml_title(xhtml: str, fallback: str) -> str:
    for pattern in [
        r"<h1\b[^>]*>(.*?)</h1>",
        r"<title\b[^>]*>(.*?)</title>",
    ]:
        match = re.search(pattern, xhtml, flags=re.IGNORECASE | re.DOTALL)
        if match:
            title = strip_html_tags(match.group(1))
            if title:
                return title
    return fallback


def build_existing_chapter_refs(epub: zipfile.ZipFile, chapter_paths: list[str]) -> list[EpubChapterRef]:
    refs: list[EpubChapterRef] = []
    known_volumes: dict[str, int] = {}

    def ensure_volume(title: str | None) -> int | None:
        if not title:
            return None
        key = normalize_key(title)
        if key not in known_volumes:
            known_volumes[key] = len(known_volumes) + 1
        return known_volumes[key]

    for index, chapter_path in enumerate(chapter_paths, start=1):
        xhtml = epub.read(chapter_path).decode("utf-8", errors="replace")
        title = get_xhtml_title(xhtml, f"Chapter {index}")
        volume_title = extract_inline_volume_title(title)
        refs.append(
            EpubChapterRef(
                index=index,
                path=chapter_path,
                title=title,
                volume_title=volume_title,
                volume_index=ensure_volume(volume_title),
            )
        )

    return refs


def extract_managed_css(existing_css: str) -> str:
    match = re.search(
        r"/\* txt_to_epub managed styles start \*/(.*?)/\* txt_to_epub managed styles end \*/",
        existing_css,
        flags=re.DOTALL,
    )
    return match.group(1).strip() if match else ""


def remove_css_rule(css: str, selector: str) -> str:
    return re.sub(
        rf"{re.escape(selector)}\s*\{{[^}}]*\}}\s*",
        "",
        css,
        flags=re.DOTALL,
    ).strip()


def remove_text_mark_css_rules(css: str) -> str:
    cleaned = re.sub(
        r"/\*\s*txt-to-epub-text-mark\b.*?\*/\s*",
        "",
        css,
        flags=re.DOTALL,
    )
    return re.sub(
        r"\.text-mark-[A-Za-z0-9_-]+\s*\{[^}]*\}\s*",
        "",
        cleaned,
        flags=re.DOTALL,
    ).strip()


def find_css_property_in_body(body: str, property_name: str) -> str | None:
    property_match = re.search(
        rf"(?:^|;)\s*{re.escape(property_name)}\s*:\s*([^;]+)",
        body,
        flags=re.IGNORECASE,
    )
    if property_match:
        return property_match.group(1).strip()
    return None


def find_css_property(css: str, selector: str, property_name: str) -> str | None:
    matches = re.findall(
        rf"{re.escape(selector)}\s*\{{([^}}]*)\}}",
        css,
        flags=re.DOTALL,
    )
    for body in reversed(matches):
        property_match = re.search(
            rf"(?:^|;)\s*{re.escape(property_name)}\s*:\s*([^;]+)",
            body,
            flags=re.IGNORECASE,
        )
        if property_match:
            return property_match.group(1).strip()
    return None


def is_bold_css_value(value: str | None) -> bool:
    if not value:
        return False
    candidate = value.strip().lower()
    if candidate in {"bold", "bolder"}:
        return True
    if candidate.isdigit():
        return int(candidate) >= 600
    return False


def parse_text_mark_rules_from_metadata(css: str) -> list[TextMarkRule]:
    pending_rules: list[tuple[str, str | None, bool]] = []
    for match in re.finditer(
        r"/\*\s*txt-to-epub-text-mark\s+class=([A-Za-z0-9_-]+)\s+"
        r"text=([^\s]+)\s+color=([^\s]+)\s+bold=([01])\s*\*/",
        css,
        flags=re.IGNORECASE,
    ):
        text = unquote(match.group(2))
        if not text:
            continue
        color = None if match.group(3) == "-" else unquote(match.group(3))
        bold = match.group(4) == "1"
        pending_rules.append((text, color, bold))
    return make_text_mark_rules(pending_rules)


def parse_text_mark_style_map(css: str) -> dict[str, tuple[str | None, bool]]:
    style_map: dict[str, tuple[str | None, bool]] = {}
    for match in re.finditer(
        r"\.(text-mark-[A-Za-z0-9_-]+)\s*\{([^}]*)\}",
        css,
        flags=re.DOTALL,
    ):
        body = match.group(2)
        color = find_css_property_in_body(body, "color")
        bold = is_bold_css_value(find_css_property_in_body(body, "font-weight"))
        style_map[match.group(1)] = (color, bold)
    return style_map


def extract_text_mark_targets_from_xhtml(xhtml: str) -> dict[str, str]:
    targets: dict[str, str] = {}
    for match in re.finditer(r"<span\b([^>]*)>(.*?)</span>", xhtml, flags=re.IGNORECASE | re.DOTALL):
        class_match = re.search(r"\bclass=(['\"])(.*?)\1", match.group(1), flags=re.IGNORECASE)
        if not class_match:
            continue
        class_names = class_match.group(2).split()
        mark_class = next((name for name in class_names if name.startswith("text-mark-")), None)
        if not mark_class or mark_class in targets:
            continue
        text = strip_html_tags(match.group(2))
        if text:
            targets[mark_class] = text
    return targets


def extract_existing_text_mark_rules(
    epub: zipfile.ZipFile,
    chapter_refs: list[EpubChapterRef],
    existing_css: str,
) -> list[TextMarkRule]:
    metadata_rules = parse_text_mark_rules_from_metadata(existing_css)
    if metadata_rules:
        return metadata_rules

    style_map = parse_text_mark_style_map(existing_css)
    if not style_map:
        return []

    targets: dict[str, str] = {}
    for chapter_ref in chapter_refs:
        xhtml = epub.read(chapter_ref.path).decode("utf-8", errors="replace")
        for css_class, text in extract_text_mark_targets_from_xhtml(xhtml).items():
            targets.setdefault(css_class, text)

    pending_rules: list[tuple[str, str | None, bool]] = []
    for css_class in sorted(style_map):
        text = targets.get(css_class)
        if not text:
            continue
        color, bold = style_map[css_class]
        pending_rules.append((text, color, bold))
    return make_text_mark_rules(pending_rules)


def build_update_css(
    existing_css: str,
    dialogue_color: str | None,
    include_chapter_image_styles: bool,
    chapter_image_size: str | None,
    text_mark_rules: list[TextMarkRule] | None,
    role_rules: list[RoleRule] | None,
) -> str:
    rules: list[str] = []
    preserved_rules = extract_managed_css(existing_css)
    if include_chapter_image_styles:
        resolved_chapter_image_size = (
            chapter_image_size
            or find_css_property(preserved_rules, ".chapter-image img", "width")
            or find_css_property(existing_css, ".chapter-image img", "width")
            or DEFAULT_CHAPTER_IMAGE_SIZE
        )
        preserved_rules = remove_css_rule(preserved_rules, ".chapter-image")
        preserved_rules = remove_css_rule(preserved_rules, ".chapter-image img")
        rules.append(
            f""".chapter-image {{
  margin: 0 auto 0.9em;
  text-align: center;
}}

.chapter-image img {{
  display: block;
  height: auto;
  margin: 0 auto;
  max-width: 100%;
  object-fit: cover;
  width: {resolved_chapter_image_size};
}}
"""
        )
    if dialogue_color:
        preserved_rules = remove_css_rule(preserved_rules, ".dialogue-text")
        rules.append(
            f""".dialogue-text {{
  color: {dialogue_color};
}}
"""
        )
    if text_mark_rules is not None:
        preserved_rules = remove_text_mark_css_rules(preserved_rules)
        text_mark_css = build_text_mark_css(text_mark_rules)
        if text_mark_css:
            rules.append(f"{text_mark_css}\n")
    if role_rules is not None:
        preserved_rules = remove_role_css_rules(preserved_rules)
        role_css = build_role_css(role_rules)
        if role_css:
            rules.append(f"{role_css}\n")

    if preserved_rules:
        rules.insert(0, preserved_rules)

    managed_block = f"""
/* txt_to_epub managed styles start */
{chr(10).join(rule.rstrip() for rule in rules)}
/* txt_to_epub managed styles end */
"""
    cleaned = re.sub(
        r"/\* txt_to_epub managed styles start \*/.*?/\* txt_to_epub managed styles end \*/",
        "",
        existing_css,
        flags=re.DOTALL,
    ).rstrip()
    if text_mark_rules is not None:
        cleaned = remove_text_mark_css_rules(cleaned).rstrip()
    if role_rules is not None:
        cleaned = remove_role_css_rules(cleaned).rstrip()
    return f"{cleaned}\n{managed_block}".lstrip()


def set_metadata_element(opf_text: str, element_name: str, value: str | None) -> tuple[str, bool]:
    if value is None:
        return opf_text, False

    escaped_value = xml_escape(value)
    pattern = rf"(<(?:dc:)?{element_name}\b[^>]*>)(.*?)(</(?:dc:)?{element_name}>)"
    replacement = rf"\g<1>{escaped_value}\g<3>"
    updated, count = re.subn(pattern, replacement, opf_text, count=1, flags=re.IGNORECASE | re.DOTALL)
    if count:
        return updated, True

    new_element = f"    <dc:{element_name}>{escaped_value}</dc:{element_name}>\n"
    updated, count = re.subn(
        r"(\s*</[^>]*metadata>)",
        f"\n{new_element}\\1",
        opf_text,
        count=1,
        flags=re.IGNORECASE,
    )
    return updated, bool(count)


def update_opf_metadata(
    opf_text: str,
    title: str | None,
    author: str | None,
    language: str | None,
) -> tuple[str, bool]:
    changed = False
    for element_name, value in [
        ("title", title),
        ("creator", author),
        ("language", language),
    ]:
        opf_text, item_changed = set_metadata_element(opf_text, element_name, value)
        changed = changed or item_changed
    if language:
        opf_text = re.sub(
            r'xml:lang="[^"]*"',
            f'xml:lang="{xml_escape(language)}"',
            opf_text,
            count=1,
        )
    return opf_text, changed


def update_nav_title(xhtml: str, title: str) -> str:
    escaped_title = xml_escape(title)
    updated = re.sub(
        r"(<title\b[^>]*>)(.*?)(</title>)",
        rf"\g<1>{escaped_title}\g<3>",
        xhtml,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    updated = re.sub(
        r"(<h1\b[^>]*>)(.*?)(</h1>)",
        rf"\g<1>{escaped_title}\g<3>",
        updated,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return updated


def update_ncx_title(ncx: str, title: str) -> str:
    escaped_title = xml_escape(title)
    return re.sub(
        r"(<docTitle>\s*<text>)(.*?)(</text>\s*</docTitle>)",
        rf"\g<1>{escaped_title}\g<3>",
        ncx,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )


def html_attr_value(attrs: list[tuple[str, str | None]], attr_name: str) -> str:
    for name, value in attrs:
        if name.lower() == attr_name and value is not None:
            return value
    return ""


def rebuild_start_tag(tag: str, attrs: list[tuple[str, str | None]], self_closing: bool = False) -> str:
    attr_text = "".join(
        f' {name}="{html.escape(value, quote=True)}"' if value is not None else f" {name}"
        for name, value in attrs
    )
    return f"<{tag}{attr_text}{'/' if self_closing else ''}>"


def should_unwrap_generated_span(attrs: list[tuple[str, str | None]], class_names: set[str]) -> bool:
    tokens = set(html_attr_value(attrs, "class").split())
    if "text-mark" in class_names and (
        "text-mark" in tokens or any(token.startswith("text-mark-") for token in tokens)
    ):
        return True
    return bool(tokens.intersection(class_names))


class GeneratedSpanUnwrapper(HTMLParser):
    def __init__(self, class_names: set[str]) -> None:
        super().__init__(convert_charrefs=False)
        self.class_names = class_names
        self.output: list[str] = []
        self.span_unwrap_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "span":
            unwrap = should_unwrap_generated_span(attrs, self.class_names)
            self.span_unwrap_stack.append(unwrap)
            if unwrap:
                return
        self.output.append(rebuild_start_tag(tag, attrs))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "span" and should_unwrap_generated_span(attrs, self.class_names):
            return
        self.output.append(rebuild_start_tag(tag, attrs, self_closing=True))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "span" and self.span_unwrap_stack:
            unwrap = self.span_unwrap_stack.pop()
            if unwrap:
                return
        self.output.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self.output.append(data)

    def handle_entityref(self, name: str) -> None:
        self.output.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.output.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl: str) -> None:
        self.output.append(f"<!{decl}>")


def unwrap_generated_spans(fragment: str, class_names: set[str]) -> str:
    parser = GeneratedSpanUnwrapper(class_names)
    parser.feed(fragment)
    parser.close()
    return "".join(parser.output)


def highlight_html_text_nodes(fragment: str) -> str:
    parts = re.split(r"(<[^>]+>)", fragment)
    highlighted: list[str] = []
    for part in parts:
        if not part or part.startswith("<"):
            highlighted.append(part)
            continue
        highlighted.append(
            DIALOGUE_PATTERN.sub(
                lambda match: f'<span class="dialogue-text">{match.group(0)}</span>',
                part,
            )
        )
    return "".join(highlighted)


def has_span_class(fragment: str, class_name: str) -> bool:
    return bool(
        re.search(
            rf"<span\b[^>]*\bclass=(['\"])(?=[^'\"]*\b{re.escape(class_name)}\b)[^'\"]*\1",
            fragment,
            flags=re.IGNORECASE,
        )
    )


def highlight_dialogue_in_xhtml(xhtml: str) -> str:
    return re.sub(
        r"(<p\b[^>]*>)(.*?)(</p>)",
        lambda match: (
            f"{match.group(1)}"
            f"{match.group(2) if has_span_class(match.group(2), 'dialogue-text') else highlight_html_text_nodes(match.group(2))}"
            f"{match.group(3)}"
        ),
        xhtml,
        flags=re.IGNORECASE | re.DOTALL,
    )


def apply_text_marks_in_xhtml(xhtml: str, text_mark_rules: list[TextMarkRule]) -> str:
    return re.sub(
        r"(<p\b[^>]*>)(.*?)(</p>)",
        lambda match: (
            f"{match.group(1)}"
            f"{apply_text_marks_to_html_text_nodes(unwrap_generated_spans(match.group(2), {'text-mark'}), text_mark_rules)}"
            f"{match.group(3)}"
        ),
        xhtml,
        flags=re.IGNORECASE | re.DOTALL,
    )


def highlight_dialogue_html_text_nodes(fragment: str, role_context: RoleMatchContext | None) -> str:
    parts = re.split(r"(<[^>]+>)", fragment)
    highlighted: list[str] = []
    for part in parts:
        if not part or part.startswith("<"):
            highlighted.append(part)
            continue
        highlighted.append(
            highlight_dialogue_text(
                html.unescape(part),
                text_mark_rules=None,
                role_context=role_context,
                apply_role_names=False,
            )
        )
    return "".join(highlighted)


def apply_roles_in_xhtml(
    xhtml: str,
    role_rules: list[RoleRule],
    text_mark_rules: list[TextMarkRule] | None,
    role_context: RoleMatchContext | None = None,
) -> str:
    role_context = role_context or build_role_match_context(role_rules)
    generated_classes = {"role-name", "role-dialogue", "dialogue-text"}
    if text_mark_rules is not None:
        generated_classes.add("text-mark")

    def replace_paragraph(match: re.Match[str]) -> str:
        content = unwrap_generated_spans(match.group(2), generated_classes)
        rendered = highlight_dialogue_html_text_nodes(content, role_context)
        if text_mark_rules is not None:
            rendered = apply_text_marks_to_html_text_nodes(rendered, text_mark_rules)
        rendered = apply_role_names_to_html_text_nodes(rendered, role_context)
        return f"{match.group(1)}{rendered}{match.group(3)}"

    return re.sub(
        r"(<p\b[^>]*>)(.*?)(</p>)",
        replace_paragraph,
        xhtml,
        flags=re.IGNORECASE | re.DOTALL,
    )


def remove_existing_chapter_image(xhtml: str) -> str:
    return re.sub(
        r"\s*<div\s+class=[\"']chapter-image[\"'][\s\S]*?</div>\s*",
        "\n",
        xhtml,
        count=1,
        flags=re.IGNORECASE,
    )


def ensure_stylesheet_link(xhtml: str, chapter_path: str, css_path: str) -> str:
    if re.search(r"<link\b[^>]+stylesheet[^>]+\.css", xhtml, flags=re.IGNORECASE):
        return xhtml
    href = xml_escape(zip_relpath(css_path, chapter_path))
    link = f'    <link rel="stylesheet" type="text/css" href="{href}"/>\n'
    if re.search(r"</head>", xhtml, flags=re.IGNORECASE):
        return re.sub(r"</head>", f"{link}  </head>", xhtml, count=1, flags=re.IGNORECASE)
    return xhtml


def insert_chapter_image(xhtml: str, chapter_ref: EpubChapterRef, image_href: str | None) -> str:
    if not image_href:
        return xhtml

    without_old = remove_existing_chapter_image(xhtml)
    title = xml_escape(chapter_ref.title)
    image_html = (
        f'    <div class="chapter-image"><img src="{xml_escape(image_href)}" '
        f'alt="{title} illustration"/></div>\n'
    )
    if re.search(r"<h1\b", without_old, flags=re.IGNORECASE):
        return re.sub(r"(\s*<h1\b)", f"\n{image_html}\\1", without_old, count=1, flags=re.IGNORECASE)
    return re.sub(
        r"(<body\b[^>]*>)",
        f"\\1\n{image_html}",
        without_old,
        count=1,
        flags=re.IGNORECASE,
    )


def choose_existing_chapter_image(
    chapter_ref: EpubChapterRef,
    chapter_image_dir: Path | None,
    chapter_image_path: Path | None,
    volume_image_dir: Path | None,
) -> tuple[Path, str] | None:
    if chapter_image_dir:
        image_path = find_indexed_image(chapter_image_dir, chapter_ref.index, ["", "chapter_", "chapter-"])
        if image_path:
            return image_path, f"chapter_{chapter_ref.index:03d}"

    if volume_image_dir and chapter_ref.volume_index:
        image_path = find_volume_image(volume_image_dir, chapter_ref.volume_index, chapter_ref.volume_title)
        if image_path:
            return image_path, f"volume_{chapter_ref.volume_index:03d}"

    if chapter_image_path:
        return chapter_image_path, "chapter_shared"
    return None


def add_manifest_item(opf_text: str, item_id: str, href: str, media_type: str, properties: str = "") -> str:
    if f'href="{href}"' in opf_text or f"href='{href}'" in opf_text:
        return opf_text
    properties_text = f' properties="{xml_escape(properties)}"' if properties else ""
    item = (
        f'    <item id="{xml_escape(item_id)}" href="{xml_escape(href)}" '
        f'media-type="{xml_escape(media_type)}"{properties_text}/>\n'
    )
    return re.sub(r"(\s*</[^>]*manifest>)", f"\n{item}\\1", opf_text, count=1, flags=re.IGNORECASE)


def set_tag_attr(tag_text: str, attr_name: str, value: str) -> str:
    escaped_value = xml_escape(value)
    pattern = rf"\b{re.escape(attr_name)}=(['\"])(.*?)\1"
    if re.search(pattern, tag_text):
        return re.sub(pattern, f'{attr_name}="{escaped_value}"', tag_text, count=1)
    return re.sub(r"\s*/?>$", f' {attr_name}="{escaped_value}"/>', tag_text, count=1)


def update_manifest_item_attrs(opf_text: str, item_id: str, attrs: dict[str, str]) -> str:
    pattern = rf"<item\b(?=[^>]*\bid=(['\"]){re.escape(item_id)}\1)[^>]*/?>"

    def replace_item(match: re.Match[str]) -> str:
        tag_text = match.group(0)
        for attr_name, value in attrs.items():
            tag_text = set_tag_attr(tag_text, attr_name, value)
        return tag_text

    return re.sub(pattern, replace_item, opf_text, count=1, flags=re.IGNORECASE)


def update_cover_page_image(xhtml: str, image_href: str) -> str:
    if re.search(r"<img\b[^>]*\bsrc=", xhtml, flags=re.IGNORECASE):
        return re.sub(
            r"(<img\b[^>]*\bsrc=)(['\"])(.*?)(\2)",
            rf"\g<1>\g<2>{xml_escape(image_href)}\g<4>",
            xhtml,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
    return xhtml


def update_existing_epub(
    input_path: Path,
    output_path: Path,
    title: str | None,
    author: str | None,
    language: str | None,
    cover_path: Path | None,
    chapter_image_dir: Path | None,
    chapter_image_path: Path | None,
    volume_image_dir: Path | None,
    chapter_image_size: str | None,
    dialogue_color: str | None,
    text_mark_rules: list[TextMarkRule] | None,
    clear_mark_text: bool,
    role_rules: list[RoleRule] | None,
) -> tuple[int, int, bool, bool]:
    if cover_path:
        require_supported_image(cover_path, "cover image")
    if chapter_image_path:
        require_supported_image(chapter_image_path, "chapter image")
    if chapter_image_dir and (not chapter_image_dir.exists() or not chapter_image_dir.is_dir()):
        raise FileNotFoundError(f"Chapter image directory not found: {chapter_image_dir}")
    if volume_image_dir and (not volume_image_dir.exists() or not volume_image_dir.is_dir()):
        raise FileNotFoundError(f"Volume image directory not found: {volume_image_dir}")

    with zipfile.ZipFile(input_path, "r") as source:
        package_path = get_epub_package_path(source)
        opf_text = source.read(package_path).decode("utf-8", errors="replace")
        manifest, spine = get_manifest_and_spine(opf_text)
        chapter_paths = get_chapter_paths(source, package_path, manifest, spine)
        chapter_refs = build_existing_chapter_refs(source, chapter_paths)
        css_path = get_css_path(package_path, manifest)
        images_dir = zip_join(package_path, "images")
        has_chapter_image_update = bool(chapter_image_dir or chapter_image_path or volume_image_dir)
        has_chapter_style_update = bool(has_chapter_image_update or chapter_image_size)
        has_role_update = role_rules is not None
        has_text_mark_update = bool(text_mark_rules is not None or clear_mark_text)
        effective_text_mark_rules = text_mark_rules
        existing_css = ""
        should_load_text_marks = bool(has_text_mark_update or has_role_update)
        if should_read_css := bool(has_chapter_style_update or dialogue_color or should_load_text_marks):
            if css_path in source.namelist():
                existing_css = source.read(css_path).decode("utf-8", errors="replace")
        if should_load_text_marks:
            if clear_mark_text:
                effective_text_mark_rules = text_mark_rules or []
            else:
                existing_text_mark_rules = extract_existing_text_mark_rules(
                    source,
                    chapter_refs,
                    existing_css,
                )
                effective_text_mark_rules = merge_text_mark_rules(
                    existing_text_mark_rules,
                    text_mark_rules or [],
                )

        should_update_css = bool(has_chapter_style_update or dialogue_color or should_load_text_marks or has_role_update)
        should_update_chapters = bool(has_chapter_image_update or dialogue_color or should_load_text_marks or has_role_update)

        replacements: dict[str, bytes] = {}
        new_manifest_items: list[tuple[str, str, str, str]] = []
        changed_chapter_count = 0
        role_context = build_role_match_context(role_rules)

        opf_text, metadata_updated = update_opf_metadata(opf_text, title, author, language)

        if should_update_css:
            replacements[css_path] = build_update_css(
                existing_css,
                dialogue_color,
                has_chapter_style_update,
                chapter_image_size,
                effective_text_mark_rules,
                role_rules,
            ).encode("utf-8")
            new_manifest_items.append(("txt-to-epub-css", zip_relpath(css_path, package_path), "text/css", ""))

        cover_updated = False
        if cover_path:
            cover_suffix = cover_path.suffix.lower()
            cover_media_type = IMAGE_MEDIA_TYPES[cover_suffix]
            cover_item = get_cover_image_item(manifest)
            if cover_item:
                cover_item_id, cover_item_attrs = cover_item
                old_cover_zip_path = zip_join(package_path, cover_item_attrs.get("href", ""))
                old_cover_suffix = posixpath.splitext(old_cover_zip_path)[1].lower()
                cover_zip_path = (
                    old_cover_zip_path
                    if old_cover_suffix == cover_suffix
                    else posixpath.join(images_dir, f"cover{cover_suffix}")
                )
                opf_text = update_manifest_item_attrs(
                    opf_text,
                    cover_item_id,
                    {
                        "href": zip_relpath(cover_zip_path, package_path),
                        "media-type": cover_media_type,
                        "properties": "cover-image",
                    },
                )
            else:
                cover_zip_path = posixpath.join(images_dir, f"cover{cover_path.suffix.lower()}")
                new_manifest_items.append(
                    (
                        "txt-to-epub-cover-image",
                        zip_relpath(cover_zip_path, package_path),
                        cover_media_type,
                        "cover-image",
                    )
                )
            replacements[cover_zip_path] = cover_path.read_bytes()
            cover_page_path = get_cover_page_path(package_path, manifest)
            if cover_page_path and cover_page_path in source.namelist():
                replacements[cover_page_path] = update_cover_page_image(
                    source.read(cover_page_path).decode("utf-8", errors="replace"),
                    zip_relpath(cover_zip_path, cover_page_path),
                ).encode("utf-8")
            cover_updated = True

        chapter_image_hrefs: dict[str, str] = {}
        if has_chapter_image_update:
            for chapter_ref in chapter_refs:
                selected = choose_existing_chapter_image(
                    chapter_ref,
                    chapter_image_dir,
                    chapter_image_path,
                    volume_image_dir,
                )
                if not selected:
                    continue
                source_image_path, asset_stem = selected
                require_supported_image(source_image_path, "chapter image")
                suffix = source_image_path.suffix.lower()
                image_zip_path = posixpath.join(images_dir, f"{asset_stem}{suffix}")
                replacements.setdefault(image_zip_path, source_image_path.read_bytes())
                chapter_image_hrefs[chapter_ref.path] = zip_relpath(image_zip_path, chapter_ref.path)
                new_manifest_items.append(
                    (
                        f"txt-to-epub-{asset_stem}",
                        zip_relpath(image_zip_path, package_path),
                        IMAGE_MEDIA_TYPES[suffix],
                        "",
                    )
                )

        if should_update_chapters:
            for chapter_ref in chapter_refs:
                xhtml = source.read(chapter_ref.path).decode("utf-8", errors="replace")
                updated = ensure_stylesheet_link(xhtml, chapter_ref.path, css_path)
                if has_chapter_image_update:
                    updated = insert_chapter_image(updated, chapter_ref, chapter_image_hrefs.get(chapter_ref.path))
                if role_rules is not None:
                    updated = apply_roles_in_xhtml(updated, role_rules, effective_text_mark_rules, role_context)
                elif dialogue_color:
                    updated = highlight_dialogue_in_xhtml(updated)
                if role_rules is None and effective_text_mark_rules is not None:
                    updated = apply_text_marks_in_xhtml(updated, effective_text_mark_rules)
                replacements[chapter_ref.path] = updated.encode("utf-8")
                changed_chapter_count += 1

        if title:
            for item in manifest.values():
                href = item.get("href", "")
                properties = item.get("properties", "")
                media_type = item.get("media-type", "")
                if href and media_type == "application/xhtml+xml" and "nav" in properties.split():
                    nav_path = zip_join(package_path, href)
                    if nav_path in source.namelist():
                        replacements[nav_path] = update_nav_title(
                            source.read(nav_path).decode("utf-8", errors="replace"),
                            title,
                        ).encode("utf-8")
                if href and media_type == "application/x-dtbncx+xml":
                    ncx_path = zip_join(package_path, href)
                    if ncx_path in source.namelist():
                        replacements[ncx_path] = update_ncx_title(
                            source.read(ncx_path).decode("utf-8", errors="replace"),
                            title,
                        ).encode("utf-8")

        seen_manifest_keys: set[str] = set()
        for item_id, href, media_type, properties in new_manifest_items:
            key = href
            if key in seen_manifest_keys:
                continue
            seen_manifest_keys.add(key)
            opf_text = add_manifest_item(opf_text, item_id, href, media_type, properties)
        replacements[package_path] = opf_text.encode("utf-8")

        with zipfile.ZipFile(output_path, "w") as target:
            if "mimetype" in source.namelist():
                target.writestr(
                    "mimetype",
                    source.read("mimetype"),
                    compress_type=zipfile.ZIP_STORED,
                )
            written = {"mimetype"} if "mimetype" in source.namelist() else set()

            for info in source.infolist():
                if info.filename in written or info.filename in replacements:
                    continue
                target.writestr(info, source.read(info.filename))
                written.add(info.filename)

            for path, data in replacements.items():
                if path in written:
                    continue
                target.writestr(path, data, compress_type=zipfile.ZIP_DEFLATED)
                written.add(path)

    return changed_chapter_count, len(chapter_image_hrefs), cover_updated, metadata_updated


def write_epub(
    output_path: Path,
    title: str,
    author: str,
    language: str,
    chapters: list[Chapter],
    cover_path: Path | None,
    chapter_image_dir: Path | None,
    chapter_image_path: Path | None,
    volume_image_dir: Path | None,
    dialogue_color: str,
    chapter_image_size: str,
    text_mark_rules: list[TextMarkRule] | None,
    role_rules: list[RoleRule] | None,
) -> None:
    book_id = str(uuid.uuid4())
    modified = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    cover_suffix = cover_path.suffix.lower() if cover_path else None

    if cover_suffix and cover_suffix not in IMAGE_MEDIA_TYPES:
        supported = ", ".join(sorted(IMAGE_MEDIA_TYPES))
        raise ValueError(f"Unsupported cover image format: {cover_suffix}. Supported: {supported}")

    attach_chapter_images(chapters, chapter_image_dir, chapter_image_path, volume_image_dir)

    nav_xhtml = build_nav_xhtml(chapters, title, cover_path is not None)
    toc_ncx = build_toc_ncx(chapters, title, book_id, cover_path is not None)
    content_opf = build_content_opf(
        chapters=chapters,
        title=title,
        author=author,
        language=language,
        book_id=book_id,
        modified=modified,
        cover_suffix=cover_suffix,
    )

    with zipfile.ZipFile(output_path, "w") as epub:
        epub.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        epub.writestr(
            "META-INF/container.xml",
            build_container_xml(),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        epub.writestr(
            "OEBPS/styles/book.css",
            build_css(dialogue_color, chapter_image_size, text_mark_rules, role_rules),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        epub.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        epub.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)
        epub.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)

        if cover_path:
            epub.writestr(
                f"OEBPS/images/cover{cover_suffix}",
                cover_path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
            )
            epub.writestr(
                "OEBPS/text/cover.xhtml",
                build_cover_xhtml(title, language, f"../images/cover{cover_suffix}"),
                compress_type=zipfile.ZIP_DEFLATED,
            )

        written_image_names: set[str] = set()
        for chapter in chapters:
            if not chapter.image_name or not chapter.image_source_path:
                continue
            if chapter.image_name in written_image_names:
                continue
            written_image_names.add(chapter.image_name)
            epub.writestr(
                f"OEBPS/images/{chapter.image_name}",
                chapter.image_source_path.read_bytes(),
                compress_type=zipfile.ZIP_DEFLATED,
            )

        for chapter in chapters:
            epub.writestr(
                f"OEBPS/text/{chapter.file_name}",
                build_chapter_xhtml(chapter, language, text_mark_rules, role_rules),
                compress_type=zipfile.ZIP_DEFLATED,
            )


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    is_epub_input = input_path.suffix.lower() == ".epub"
    if args.in_place and not is_epub_input:
        raise ValueError("--in-place is only available when the input file is an .epub.")
    if args.in_place and args.output:
        raise ValueError("Use either --in-place or --output, not both.")

    cover_path = Path(args.cover).expanduser().resolve() if args.cover else None
    if cover_path and not cover_path.exists():
        raise FileNotFoundError(f"Cover image not found: {cover_path}")
    chapter_image_dir = (
        Path(args.chapter_image_dir).expanduser().resolve() if args.chapter_image_dir else None
    )
    chapter_image_path = (
        Path(args.chapter_image).expanduser().resolve() if args.chapter_image else None
    )
    volume_image_dir = (
        Path(args.volume_image_dir).expanduser().resolve() if args.volume_image_dir else None
    )
    dialogue_color = validate_color_value(args.dialogue_color) if args.dialogue_color else None
    chapter_image_size = validate_css_size(args.chapter_image_size) if args.chapter_image_size else None
    text_mark_rules = parse_text_mark_rules(args.mark_text)
    role_config_path = Path(args.role_config).expanduser().resolve() if args.role_config else None
    role_rules = load_role_config(role_config_path)

    if is_epub_input:
        output_path = Path(args.output).expanduser().resolve() if args.output else input_path
        update_original_file = output_path == input_path
        write_path = (
            input_path.with_name(f".{input_path.stem}.{uuid.uuid4().hex}.tmp.epub")
            if update_original_file
            else output_path
        )
        chapters_count, images_count, cover_updated, metadata_updated = update_existing_epub(
            input_path=input_path,
            output_path=write_path,
            title=args.title,
            author=args.author,
            language=args.language,
            cover_path=cover_path,
            chapter_image_dir=chapter_image_dir,
            chapter_image_path=chapter_image_path,
            volume_image_dir=volume_image_dir,
            chapter_image_size=chapter_image_size,
            dialogue_color=dialogue_color,
            text_mark_rules=text_mark_rules,
            clear_mark_text=args.clear_mark_text,
            role_rules=role_rules,
        )
        backup_path: Path | None = None
        if update_original_file:
            backup_path = build_pre_update_backup_path(input_path)
            try:
                input_path.replace(backup_path)
                write_path.replace(input_path)
            except Exception:
                if not input_path.exists() and backup_path.exists():
                    backup_path.replace(input_path)
                raise

        print(f"Updated: {output_path}")
        if backup_path:
            print(f"Backup: {backup_path}")
        print(f"Chapters touched: {chapters_count}")
        print(f"Chapter images added/replaced: {images_count}")
        print(f"Cover updated: {'yes' if cover_updated else 'no'}")
        print(f"Metadata updated: {'yes' if metadata_updated else 'no'}")
        return 0

    output_path = (
        Path(args.output).expanduser().resolve()
        if args.output
        else input_path.with_suffix(".epub")
    )
    if output_path == input_path:
        raise ValueError("Output path must be different from the input path.")

    raw_bytes = input_path.read_bytes()
    text, encoding = detect_encoding(raw_bytes, args.encoding)
    title = args.title or input_path.stem
    author = args.author or "Unknown"
    language = args.language or "zh-CN"
    dialogue_color = dialogue_color or DEFAULT_DIALOGUE_COLOR
    chapter_image_size = chapter_image_size or DEFAULT_CHAPTER_IMAGE_SIZE
    chapters = build_chapters(
        text=text,
        chapter_pattern=args.chapter_pattern,
        volume_pattern=args.volume_pattern,
        max_title_length=args.max_title_length,
        no_split=args.no_split,
    )

    write_epub(
        output_path=output_path,
        title=title,
        author=author,
        language=language,
        chapters=chapters,
        cover_path=cover_path,
        chapter_image_dir=chapter_image_dir,
        chapter_image_path=chapter_image_path,
        volume_image_dir=volume_image_dir,
        dialogue_color=dialogue_color,
        chapter_image_size=chapter_image_size,
        text_mark_rules=text_mark_rules,
        role_rules=role_rules,
    )

    print(f"Created: {output_path}")
    print(f"Detected encoding: {encoding}")
    print(f"Chapters: {len(chapters)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)

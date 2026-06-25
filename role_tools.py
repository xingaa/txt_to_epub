from __future__ import annotations

import argparse
import colorsys
import csv
import html
import json
import posixpath
import re
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET


SPEECH_VERBS = (
    "说道|说|道|问道|问|答道|答|笑道|冷笑道|轻声道|低声道|柔声道|沉声道|"
    "喝道|喊道|叫道|怒道|骂道|叹道|喃喃道|开口道|开口|回应道|回道"
)
CHAPTER_PATTERN = re.compile(
    r"^\s*(第\s*[0-9零〇一二三四五六七八九十百千万两\d]+\s*[章节回卷部篇集话节]\s*.*|"
    r"序章.*|楔子.*|引子.*|终章.*|尾声.*|番外.*)\s*$",
    re.IGNORECASE,
)
SPEAKER_BEFORE_QUOTE = re.compile(
    rf"([\u4e00-\u9fff]{{2,8}})[^“”\"「」『』‘’\n]{{0,18}}(?:{SPEECH_VERBS})[：:，,\s]*[“\"「『‘]"
)
SPEAKER_AFTER_QUOTE = re.compile(
    rf"[”\"」』’][。！？!?，,\s]*([\u4e00-\u9fff]{{2,8}})[^。！？!?“”\"「」『』‘’\n]{{0,18}}(?:{SPEECH_VERBS})"
)
RELATION_PATTERN = re.compile(
    r"([\u4e00-\u9fff]{2,4})[与和同跟、]([\u4e00-\u9fff]{2,4})"
)
ROLE_TITLE_PATTERN = re.compile(
    r"([\u4e00-\u9fff]{1,4})(真人|仙子|师姐|师妹|师兄|师弟|姑娘|公子|小姐|夫人|娘娘|掌门|长老|先生|师父|师傅|前辈|道友)"
)
IDENTITY_NAME_PATTERN = re.compile(
    r"(?:名叫|叫做|叫作|唤作|名为|名唤|取名|暂且叫|便叫|就叫)([\u4e00-\u9fff]{2,4})"
)
QUOTE_PATTERN = re.compile(r"[“\"「『‘][^”\"」』’\n]{1,160}[”\"」』’]")
VOICE_ADVERBS = "轻声|低声|柔声|沉声|冷声|厉声|大声|小声|缓声|温声|喃喃|冷笑|笑"
SPEAKER_ACTIONS = (
    "忽然|微微|缓缓|轻轻|看向|望向|瞥向|转头|抬头|低头|皱眉|点点头|点头|摇摇头|摇头|"
    "眨眨眼|眨眼|"
    "笑了|冷笑|沉默|闻言|咬牙|眯眼|起身|开口|说道|问道|答道|笑道|道|说|问|答|笑"
)
LEADING_CONTEXT_PATTERN = re.compile(
    r"^(?:这时|此时|随后|接着|紧接着|下一刻|片刻后|闻言|话音落下|说罢|说完|"
    r"只见|却见|但见|便见|又见|于是|然后|而|却|但|可|那|这)[，,\s]*"
)

NAME_SUFFIXES = [
    "轻声",
    "低声",
    "柔声",
    "沉声",
    "冷笑",
    "喃喃",
    "开口",
    "回应",
    "问道",
    "说道",
    "答道",
    "笑道",
    "喝道",
    "喊道",
    "叫道",
    "怒道",
    "叹道",
    "回道",
    "问",
    "说",
    "道",
    "答",
    "笑",
    "喝",
    "喊",
    "叫",
    "怒",
    "叹",
    "回",
    "真人",
    "仙子",
    "师姐",
    "师妹",
    "师兄",
    "师弟",
    "姑娘",
    "公子",
    "小姐",
    "夫人",
    "娘娘",
    "掌门",
    "长老",
    "先生",
    "师父",
    "师傅",
    "前辈",
    "道友",
    "平静",
    "淡淡",
    "冷淡",
    "认真",
    "凝重",
    "疑惑",
    "无奈",
    "好奇",
    "轻笑",
    "苦笑",
    "微笑",
    "抬眼",
    "垂眸",
    "垂眼",
    "眯眼",
    "睁眼",
    "闭眼",
]
STOPWORDS = {
    "众人",
    "有人",
    "无人",
    "男人",
    "女人",
    "男子",
    "女子",
    "少年",
    "少女",
    "青年",
    "老者",
    "几人",
    "两人",
    "三人",
    "众女",
    "众弟子",
    "弟子",
    "师姐",
    "师妹",
    "师兄",
    "师弟",
    "真人",
    "仙子",
    "掌门",
    "长老",
    "对方",
    "自己",
    "没有",
    "说道",
    "他们",
    "她们",
    "我们",
    "你们",
    "看着",
    "忽然",
    "已经",
    "只是",
    "不是",
    "就是",
    "还是",
    "然后",
    "如今",
    "此刻",
    "此时",
    "这里",
    "那里",
    "一道",
    "一阵",
    "一些",
    "一种",
    "这个",
    "那个",
    "这些",
    "那些",
    "自然",
    "便是",
    "觉得",
    "仙气",
    "魔气",
    "剑气",
    "灵气",
    "气息",
    "声音",
    "声道",
    "问道",
    "笑道",
    "开口",
    "轻声",
    "低声",
    "柔声",
    "沉声",
    "方才",
    "在她",
    "在他",
    "开始",
    "于是",
    "不知",
    "不过",
    "所以",
    "多谢",
    "他的",
    "她的",
    "一名",
    "几名",
    "宗门",
    "感觉",
    "而且",
    "见到",
    "转头",
    "想着",
    "飞雪",
    "其实",
    "真是",
    "目光",
    "有一",
    "还有",
    "虽然",
    "自己的",
    "着他",
    "着她",
    "看向",
    "望向",
    "心中",
    "眼中",
    "身旁",
    "身边",
    "面前",
    "之后",
    "之前",
    "一旁",
    "一声",
    "一下",
    "此人",
    "那人",
    "一人",
    "众妖",
    "众修",
    "众仙",
    "众魔",
    "丫头",
    "姑娘",
    "公子",
    "小姐",
    "夫人",
}
PREFIX_NOISE_SUFFIXES = {
    "的",
    "也",
    "便",
    "就",
    "才",
    "却",
    "又",
    "还",
    "仍",
    "都",
    "正",
    "已",
    "并",
    "更",
    "先",
    "再",
    "只",
    "不",
    "没",
    "很",
    "略",
    "微",
    "忽",
    "方",
    "似",
    "将",
    "把",
    "被",
    "让",
    "与",
    "和",
    "同",
    "跟",
    "向",
    "朝",
    "对",
    "在",
    "从",
    "为",
    "因",
    "若",
    "如",
    "平",
    "想",
    "见",
    "轻",
    "拱",
    "点",
    "摇",
    "笑",
    "看",
    "望",
    "问",
    "说",
    "道",
    "答",
    "叹",
    "喊",
    "叫",
    "喝",
    "怒",
    "闻",
    "想了",
    "想起",
    "想来",
    "点头",
    "拱手",
    "见状",
    "轻声",
    "轻喊",
    "平静",
    "诚恳",
    "认真",
    "淡淡",
    "缓缓",
    "微微",
    "抬头",
    "低头",
    "转头",
    "摇头",
    "眨眼",
    "皱眉",
    "垂眸",
    "垂眼",
    "眯眼",
    "闻言",
    "起身",
    "沉默",
    "一怔",
    "一愣",
    "看向",
    "望向",
    "瞥向",
    "说道",
    "问道",
    "答道",
    "笑道",
    "喝道",
    "喊道",
    "叫道",
    "怒道",
    "叹道",
    "回道",
    "想了想",
    "点点头",
    "摇摇头",
    "眨眨眼",
}
COLOR_PALETTE = [
    "#FFD166",
    "#8BD3FF",
    "#FF8FAB",
    "#B8F2C2",
    "#D7B8FF",
    "#FFB86B",
    "#7DD3C7",
    "#FCA5A5",
    "#A7F3D0",
    "#C4B5FD",
    "#FDE68A",
    "#93C5FD",
]


@dataclass
class Candidate:
    name: str
    total_count: int
    speech_clue_count: int
    title_clue_count: int
    identity_clue_count: int
    relation_count: int
    chapter_count: int
    score: int
    example: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract candidate role names from a TXT or EPUB novel and generate a roles.json template."
    )
    parser.add_argument("input", help="Source .txt or .epub novel path.")
    parser.add_argument(
        "--encoding",
        help="Force text encoding such as utf-8 or gb18030.",
    )
    parser.add_argument(
        "--candidates",
        default="roles_candidates.csv",
        help="Output CSV path. Defaults to roles_candidates.csv.",
    )
    parser.add_argument(
        "--config",
        default="roles.json",
        help="Output role config template path. Defaults to roles.json.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=80,
        help="Maximum candidates written to roles.json. Defaults to 80.",
    )
    parser.add_argument(
        "--candidate-limit",
        type=int,
        default=100,
        help="Maximum candidates written to the CSV. Defaults to 100. Use 0 for all candidates.",
    )
    parser.add_argument(
        "--min-count",
        type=int,
        default=3,
        help="Minimum total appearance count for a candidate. Defaults to 3.",
    )
    return parser.parse_args()


def detect_encoding(raw_bytes: bytes, preferred: str | None) -> tuple[str, str]:
    if preferred:
        return raw_bytes.decode(preferred), preferred
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return raw_bytes.decode("utf-8-sig"), "utf-8-sig"
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        return raw_bytes.decode("utf-16"), "utf-16"
    for encoding in ["utf-8", "gb18030", "big5", "utf-16"]:
        try:
            return raw_bytes.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace"), "utf-8-replace"


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")


def local_xml_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def zip_join(base_path: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_path), href))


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


def get_epub_chapter_paths(epub: zipfile.ZipFile, package_path: str) -> list[str]:
    opf_text = epub.read(package_path).decode("utf-8", errors="replace")
    root = ET.fromstring(opf_text.encode("utf-8"))
    manifest: dict[str, dict[str, str]] = {}
    spine: list[str] = []

    for element in root.iter():
        name = local_xml_name(element.tag)
        if name == "item" and element.attrib.get("id"):
            manifest[element.attrib["id"]] = dict(element.attrib)
        elif name == "itemref" and element.attrib.get("idref"):
            spine.append(element.attrib["idref"])

    chapter_paths: list[str] = []
    for idref in spine:
        item = manifest.get(idref)
        if not item:
            continue
        href = item.get("href", "")
        media_type = item.get("media-type", "")
        properties = item.get("properties", "")
        lower_id = idref.lower()
        lower_href = posixpath.basename(href).lower()
        if media_type not in {"application/xhtml+xml", "text/html"}:
            continue
        if "nav" in properties.split():
            continue
        if "cover" in lower_id or lower_href.startswith("cover"):
            continue
        chapter_paths.append(zip_join(package_path, href))

    if chapter_paths:
        return [path for path in chapter_paths if path in epub.namelist()]

    fallback = []
    for name in epub.namelist():
        lower_name = name.lower()
        basename = posixpath.basename(lower_name)
        if not lower_name.endswith((".xhtml", ".html", ".htm")):
            continue
        if basename.startswith(("nav", "toc", "cover")):
            continue
        fallback.append(name)
    return sorted(fallback)


def xhtml_to_text(xhtml: str) -> str:
    text = re.sub(r"<\?xml[^>]*>", "", xhtml, flags=re.IGNORECASE)
    text = re.sub(r"<!DOCTYPE[^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<(script|style|head|nav)\b[\s\S]*?</\1>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<br\b[^>]*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div|h[1-6]|li|section|article|body)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_epub_text(path: Path) -> str:
    chapter_texts: list[str] = []
    with zipfile.ZipFile(path, "r") as epub:
        package_path = get_epub_package_path(epub)
        chapter_paths = get_epub_chapter_paths(epub, package_path)
        if not chapter_paths:
            raise ValueError("Could not find chapter XHTML files in EPUB.")
        for chapter_path in chapter_paths:
            xhtml = epub.read(chapter_path).decode("utf-8", errors="replace")
            chapter_text = xhtml_to_text(xhtml)
            if chapter_text:
                chapter_texts.append(chapter_text)
    return normalize_text("\n".join(chapter_texts))


def clean_name(raw_name: str) -> str | None:
    name = re.sub(r"\s+", "", raw_name)
    name = name.strip("“”\"「」『』‘’：:，,。！？!?；;、（）()[]【】")
    changed = True
    while changed:
        changed = False
        for suffix in NAME_SUFFIXES:
            if name.endswith(suffix) and len(name) > len(suffix) + 1:
                name = name[: -len(suffix)]
                changed = True
                break
    if not (2 <= len(name) <= 4):
        return None
    if name in STOPWORDS:
        return None
    if name.startswith(("“", "”", "\"", "「", "」", "『", "』", "‘", "’")):
        return None
    if re.search(r"[这那此本每各其何谁哪什么怎么为何]", name):
        return None
    return name


def split_chapters(text: str) -> list[str]:
    chapters: list[list[str]] = [[]]
    for line in text.splitlines():
        if CHAPTER_PATTERN.match(line.strip()) and chapters[-1]:
            chapters.append([])
        chapters[-1].append(line)
    return ["\n".join(lines) for lines in chapters if any(line.strip() for line in lines)]


def compact_example(text: str, name: str) -> str:
    index = text.find(name)
    if index < 0:
        return ""
    start = max(0, index - 28)
    end = min(len(text), index + len(name) + 48)
    return re.sub(r"\s+", " ", text[start:end]).strip()


def strip_leading_context(segment: str) -> str:
    cleaned = segment.strip()
    previous = None
    while previous != cleaned:
        previous = cleaned
        cleaned = LEADING_CONTEXT_PATTERN.sub("", cleaned).strip()
    return cleaned


def strip_trailing_speech(segment: str) -> str:
    return re.sub(
        rf"(?:{VOICE_ADVERBS})?(?:{SPEECH_VERBS})[：:，,\s]*$",
        "",
        segment.strip(),
    ).strip()


def candidate_from_speaker_segment(segment: str) -> str | None:
    cleaned = strip_leading_context(strip_trailing_speech(segment))
    if not cleaned:
        return None

    tail = re.split(r"[，,]", cleaned)[-1]
    match = re.search(rf"([\u4e00-\u9fff]{{2,4}}?)(?:{SPEAKER_ACTIONS})", tail)
    if match:
        name = clean_name(match.group(1))
        if name:
            return name

    match = re.search(rf"([\u4e00-\u9fff]{{2,4}}?)(?:{SPEAKER_ACTIONS})", cleaned)
    if match:
        name = clean_name(match.group(1))
        if name:
            return name

    first_clause = re.split(r"[，,]", cleaned)[0]
    for length in [4, 3, 2]:
        if len(first_clause) >= length:
            name = clean_name(first_clause[:length])
            if name:
                return name
    return None


def collect_speaker_names(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for match in QUOTE_PATTERN.finditer(text):
        quote_start, quote_end = match.span()
        before = text[max(0, quote_start - 80):quote_start]
        after = text[quote_end:quote_end + 80]

        after_segment = re.split(r"[。！？!?；;\n]", after, maxsplit=1)[0]
        after_match = re.match(
            rf"^[。！？!?，,\s]*([\u4e00-\u9fff]{{2,4}}?)(?:{VOICE_ADVERBS})?(?:{SPEECH_VERBS})",
            after_segment,
        )
        if after_match:
            name = clean_name(after_match.group(1))
            if name:
                counts[name] += 1
                continue

        before_segment = re.split(r"[。！？!?；;\n]", before)[-1]
        if not re.search(rf"(?:{SPEECH_VERBS})[：:，,\s]*$", before_segment.strip()):
            continue
        name = candidate_from_speaker_segment(before_segment)
        if name:
            counts[name] += 1
    return counts


def collect_title_names(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for match in ROLE_TITLE_PATTERN.finditer(text):
        name = clean_name(match.group(1))
        if name:
            counts[name] += 1
    return counts


def collect_identity_names(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for match in IDENTITY_NAME_PATTERN.finditer(text):
        name = clean_name(match.group(1))
        if name:
            counts[name] += 1
    return counts


def is_prefixed_noise_candidate(item: Candidate, candidates_by_name: dict[str, Candidate]) -> bool:
    if item.title_clue_count > 0 or item.identity_clue_count > 0:
        return False
    for prefix_length in range(2, len(item.name)):
        prefix = item.name[:prefix_length]
        base = candidates_by_name.get(prefix)
        if not base or base.score <= item.score:
            continue
        suffix = item.name[prefix_length:]
        if suffix in PREFIX_NOISE_SUFFIXES:
            return True
    return False


def remove_prefixed_noise_candidates(candidates: list[Candidate]) -> list[Candidate]:
    candidates_by_name = {item.name: item for item in candidates}
    return [
        item
        for item in candidates
        if not is_prefixed_noise_candidate(item, candidates_by_name)
    ]


def collect_candidates(text: str, min_count: int) -> list[Candidate]:
    speech_counts = collect_speaker_names(text)
    title_counts = collect_title_names(text)
    identity_counts = collect_identity_names(text)
    relation_counts: Counter[str] = Counter()

    for match in RELATION_PATTERN.finditer(text):
        for group_index in [1, 2]:
            name = clean_name(match.group(group_index))
            if name:
                relation_counts[name] += 1

    candidate_names = set(speech_counts) | set(title_counts) | set(identity_counts)
    chapters = split_chapters(text)
    chapter_hits: dict[str, int] = defaultdict(int)
    for chapter in chapters:
        for name in candidate_names:
            if name in chapter:
                chapter_hits[name] += 1

    candidates: list[Candidate] = []
    for name in candidate_names:
        total_count = text.count(name)
        if total_count < min_count:
            continue
        speech_clue_count = speech_counts[name]
        title_clue_count = title_counts[name]
        identity_clue_count = identity_counts[name]
        relation_count = relation_counts[name]
        chapter_count = chapter_hits[name]
        if speech_clue_count < 2 and title_clue_count < 2 and identity_clue_count < 1:
            continue

        capped_total = min(total_count, 180)
        capped_chapters = min(chapter_count, 90)
        capped_titles = min(title_clue_count, 12)
        capped_relations = min(relation_count, 20)
        score = (
            speech_clue_count * 35
            + capped_titles * 12
            + identity_clue_count * 30
            + capped_relations * 3
            + capped_chapters * 2
            + capped_total
        )
        candidates.append(
            Candidate(
                name=name,
                total_count=total_count,
                speech_clue_count=speech_clue_count,
                title_clue_count=title_clue_count,
                identity_clue_count=identity_clue_count,
                relation_count=relation_count,
                chapter_count=chapter_count,
                score=score,
                example=compact_example(text, name),
            )
        )

    sorted_candidates = sorted(
        candidates,
        key=lambda item: (
            item.score,
            item.speech_clue_count,
            item.title_clue_count,
            item.identity_clue_count,
            item.total_count,
        ),
        reverse=True,
    )
    return remove_prefixed_noise_candidates(sorted_candidates)


def write_candidates_csv(path: Path, candidates: list[Candidate], limit: int) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    selected = candidates if limit <= 0 else candidates[:limit]
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "角色名",
                "出现次数",
                "对白线索次数",
                "称谓线索次数",
                "取名线索次数",
                "关系线索次数",
                "出现章节数",
                "评分",
                "示例",
            ]
        )
        for item in selected:
            writer.writerow(
                [
                    item.name,
                    item.total_count,
                    item.speech_clue_count,
                    item.title_clue_count,
                    item.identity_clue_count,
                    item.relation_count,
                    item.chapter_count,
                    item.score,
                    item.example,
                ]
            )
    return len(selected)


def role_id_from_name(name: str, index: int) -> str:
    ascii_id = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-_")
    return ascii_id or f"role_{index:03d}"


def generated_role_color(index: int) -> str:
    hue = ((index - 1) * 0.618033988749895) % 1.0
    lightness = 0.64 if index % 2 else 0.56
    saturation = 0.62 + (index % 3) * 0.06
    red, green, blue = colorsys.hls_to_rgb(hue, lightness, saturation)
    return f"#{round(red * 255):02X}{round(green * 255):02X}{round(blue * 255):02X}"


def unique_role_color(index: int, used_colors: set[str]) -> str:
    attempt = 0
    while True:
        if index <= len(COLOR_PALETTE) and attempt == 0:
            color = COLOR_PALETTE[index - 1]
        else:
            color = generated_role_color(index + attempt * 997)
        color_key = color.upper()
        if color_key not in used_colors:
            used_colors.add(color_key)
            return color
        attempt += 1


def write_roles_config(path: Path, candidates: list[Candidate], limit: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    roles = []
    used_colors: set[str] = set()
    for index, item in enumerate(candidates[:limit], start=1):
        roles.append(
            {
                "id": role_id_from_name(item.name, index),
                "names": [item.name],
                "color": unique_role_color(index, used_colors),
                "bold": False,
                "dialogue": True,
            }
        )
    config = {"roles": roles}
    path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if input_path.suffix.lower() == ".epub":
        text = extract_epub_text(input_path)
        encoding = "epub/xhtml"
    else:
        text, encoding = detect_encoding(input_path.read_bytes(), args.encoding)
        text = normalize_text(text)
    candidates = collect_candidates(text, args.min_count)

    candidates_path = Path(args.candidates).expanduser().resolve()
    config_path = Path(args.config).expanduser().resolve()
    written_candidates = write_candidates_csv(candidates_path, candidates, args.candidate_limit)
    write_roles_config(config_path, candidates, args.limit)

    print(f"Detected encoding: {encoding}")
    print(f"Candidates: {len(candidates)}")
    print(f"CSV candidates written: {written_candidates}")
    print(f"CSV: {candidates_path}")
    print(f"Role config template: {config_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

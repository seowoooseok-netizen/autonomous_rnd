from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from pathlib import Path

import pymupdf
from dotenv import load_dotenv
from openai import OpenAI

BASE = Path(__file__).resolve().parent
load_dotenv(BASE.parent / ".env")

SAMPLES = BASE / "samples"
ORGANIZED_DIR = SAMPLES / "_organized"
TXT_DIR = ORGANIZED_DIR / "txt"
CHUNKS_DIR = ORGANIZED_DIR / "chunks"
GROUPS_DIR = ORGANIZED_DIR / "groups"
PDF_MAP_PATH = ORGANIZED_DIR / "pdf_map.json"
SIMILARITY_PATH = ORGANIZED_DIR / "similarity.json"
GROUPS_JSON_PATH = ORGANIZED_DIR / "groups.json"

client = OpenAI()
PDF_MAP: dict[str, str] = {}


def _resolve_path(path_str: str) -> Path:
    path = Path(path_str)
    if not path.is_absolute():
        path = BASE / path
    return path.resolve()


def _load_pdf_map() -> dict[str, str]:
    global PDF_MAP
    if PDF_MAP_PATH.exists():
        PDF_MAP = json.loads(PDF_MAP_PATH.read_text(encoding="utf-8"))
    return PDF_MAP


def _save_pdf_map() -> None:
    ORGANIZED_DIR.mkdir(parents=True, exist_ok=True)
    PDF_MAP_PATH.write_text(json.dumps(PDF_MAP, ensure_ascii=False, indent=2), encoding="utf-8")


def split_text(text: str, chunk_size: int = 280, overlap: int = 60) -> list[str]:
    text = re.sub(r"\s+", " ", text.strip())
    if len(text) <= chunk_size:
        return [text]
    chunks, start = [], 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return chunks


def tokenize(text: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[가-힣a-zA-Z0-9]+", text) if len(t) > 1}


def jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def read_pdf_text(pdf_path: Path) -> str:
    doc = pymupdf.open(pdf_path)
    return "\n".join(page.get_text() for page in doc)


def chunk_stem(name: str) -> str:
    stem = Path(name).stem
    return re.sub(r"[^\w가-힣\-]+", "_", stem)[:40].strip("_")


def _unique_txt_path(pdf_path: Path) -> Path:
    base = TXT_DIR / f"{pdf_path.stem}.txt"
    if not base.exists():
        return base
    suffix = chunk_stem(str(pdf_path.relative_to(SAMPLES)))
    return TXT_DIR / f"{suffix}.txt"


# ── Tool 1: PDF → txt ─────────────────────────────────────────────

def convert_pdfs_to_txt(folder_path: str = "samples") -> str:
    """폴더(하위 포함) 안의 PDF를 txt로 변환."""
    folder = _resolve_path(folder_path)
    TXT_DIR.mkdir(parents=True, exist_ok=True)

    global PDF_MAP
    PDF_MAP = {}
    for old_txt in TXT_DIR.glob("*.txt"):
        old_txt.unlink()

    results = []
    for pdf_path in sorted(folder.rglob("*.pdf")):
        if "_organized" in pdf_path.parts:
            continue

        text = read_pdf_text(pdf_path)
        txt_path = _unique_txt_path(pdf_path)
        txt_path.write_text(text, encoding="utf-8")
        PDF_MAP[txt_path.name] = str(pdf_path.relative_to(BASE))

        results.append({
            "pdf": str(pdf_path.relative_to(BASE)),
            "txt": str(txt_path.relative_to(BASE)),
            "chars": len(text),
        })

    _save_pdf_map()
    return json.dumps(
        {"count": len(results), "output_dir": str(TXT_DIR.relative_to(BASE)), "files": results},
        ensure_ascii=False,
        indent=2,
    )


# ── Tool 2: txt → chunk ─────────────────────────────────────────────

def convert_txt_to_chunks(
    folder_path: str | None = None,
    txt_file: str | None = None,
    chunk_size: int = 280,
    overlap: int = 60,
) -> str:
    """txt 파일을 chunk JSON으로 변환."""
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)

    if txt_file:
        txt_paths = [_resolve_path(txt_file)]
    elif folder_path:
        txt_paths = sorted(_resolve_path(folder_path).glob("*.txt"))
    else:
        txt_paths = sorted(TXT_DIR.glob("*.txt"))

    results = []
    for txt_path in txt_paths:
        text = txt_path.read_text(encoding="utf-8")
        prefix = chunk_stem(txt_path.name)
        chunks = [
            {
                "chunk_id": f"{prefix}_C{i:03d}",
                "source_txt": txt_path.name,
                "text": chunk,
            }
            for i, chunk in enumerate(split_text(text, chunk_size, overlap), 1)
        ]

        out_path = CHUNKS_DIR / f"{txt_path.stem}_chunks.json"
        out_path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        results.append({
            "txt": str(txt_path.relative_to(BASE)),
            "chunks_file": str(out_path.relative_to(BASE)),
            "chunk_count": len(chunks),
        })

    return json.dumps(
        {"count": len(results), "output_dir": str(CHUNKS_DIR.relative_to(BASE)), "files": results},
        ensure_ascii=False,
        indent=2,
    )


# ── Tool 3: txt 간 유사도 ───────────────────────────────────────────

def compute_txt_similarity(folder_path: str | None = None) -> str:
    """txt 파일 쌍별 Jaccard 유사도(토큰 겹침) 계산."""
    _load_pdf_map()
    folder = _resolve_path(folder_path) if folder_path else TXT_DIR
    txt_paths = sorted(p for p in folder.glob("*.txt") if p.name in PDF_MAP)
    if len(txt_paths) < 2:
        return json.dumps({"error": "유사도 계산에 txt 2개 이상 필요", "count": len(txt_paths)}, ensure_ascii=False)

    token_cache = {p.name: tokenize(p.read_text(encoding="utf-8")) for p in txt_paths}
    pairs = []
    names = [p.name for p in txt_paths]

    for i, name_a in enumerate(names):
        for name_b in names[i + 1:]:
            sim = jaccard_similarity(token_cache[name_a], token_cache[name_b])
            pairs.append({"txt_a": name_a, "txt_b": name_b, "similarity": round(sim, 4)})

    pairs.sort(key=lambda x: x["similarity"], reverse=True)
    result = {"count": len(names), "pair_count": len(pairs), "pairs": pairs}
    SIMILARITY_PATH.parent.mkdir(parents=True, exist_ok=True)
    SIMILARITY_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return json.dumps(result, ensure_ascii=False, indent=2)


# ── Tool 4: 유사도 기반 그루핑 ─────────────────────────────────────

def _suggest_group_name(txt_files: list[str]) -> str:
    counter: Counter[str] = Counter()
    for txt_name in txt_files:
        path = TXT_DIR / txt_name
        if path.exists():
            counter.update(tokenize(path.read_text(encoding="utf-8")))
    top = [w for w, _ in counter.most_common(3)]
    if top:
        return "_".join(top)[:50]
    return chunk_stem(Path(txt_files[0]).stem)


def _union_find_group(names: list[str], pairs: list[dict], threshold: float) -> list[list[str]]:
    parent = {n: n for n in names}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for pair in pairs:
        if pair["similarity"] >= threshold:
            union(pair["txt_a"], pair["txt_b"])

    clusters: dict[str, list[str]] = {}
    for name in names:
        root = find(name)
        clusters.setdefault(root, []).append(name)

    return [sorted(group) for group in clusters.values()]


def group_by_similarity(similarity_threshold: float = 0.08) -> str:
    """유사도 결과를 바탕으로 txt 파일 그룹 생성."""
    if not SIMILARITY_PATH.exists():
        return json.dumps({"error": "먼저 compute_txt_similarity()를 실행하세요."}, ensure_ascii=False)

    data = json.loads(SIMILARITY_PATH.read_text(encoding="utf-8"))
    txt_names = sorted({p["txt_a"] for p in data["pairs"]} | {p["txt_b"] for p in data["pairs"]})
    clusters = _union_find_group(txt_names, data["pairs"], similarity_threshold)

    groups = []
    for i, txt_files in enumerate(clusters, 1):
        mapped = [t for t in txt_files if t in _load_pdf_map()]
        if not mapped:
            continue
        groups.append({
            "group_id": f"G{i:02d}",
            "txt_files": mapped,
            "suggested_name": _suggest_group_name(mapped),
            "size": len(mapped),
        })

    result = {"threshold": similarity_threshold, "group_count": len(groups), "groups": groups}
    GROUPS_JSON_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return json.dumps(result, ensure_ascii=False, indent=2)


# ── Tool 5: 그룹 폴더 생성 + PDF 복사 ─────────────────────────────

def create_group_folders_and_copy_pdfs(groups: list[dict]) -> str:
    """그룹명 폴더를 만들고 각 PDF 복사본 저장 (원본 유지)."""
    _load_pdf_map()
    GROUPS_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    for group in groups:
        group_name = re.sub(r'[\\/:*?"<>|]', "_", group["group_name"].strip()) or "기타"
        txt_files = group.get("txt_files") or []
        dest_dir = GROUPS_DIR / group_name
        dest_dir.mkdir(parents=True, exist_ok=True)

        copied = []
        for txt_name in txt_files:
            pdf_rel = PDF_MAP.get(txt_name)
            if not pdf_rel:
                copied.append({"txt": txt_name, "error": "pdf_map에 없음"})
                continue

            src = _resolve_path(pdf_rel)
            if not src.exists():
                copied.append({"txt": txt_name, "error": f"PDF 없음: {pdf_rel}"})
                continue

            dest = dest_dir / src.name
            shutil.copy2(src, dest)
            copied.append({
                "txt": txt_name,
                "pdf": src.name,
                "copied_to": str(dest.relative_to(BASE)),
            })

        results.append({
            "group_name": group_name,
            "folder": str(dest_dir.relative_to(BASE)),
            "files": copied,
        })

    return json.dumps({"group_count": len(results), "results": results}, ensure_ascii=False, indent=2)


# ── Agent ───────────────────────────────────────────────────────────

AGENT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "convert_pdfs_to_txt",
            "description": "폴더 내 PDF를 txt로 변환해 samples/_organized/txt/ 에 저장.",
            "parameters": {
                "type": "object",
                "properties": {"folder_path": {"type": "string", "description": "기본값 samples"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "convert_txt_to_chunks",
            "description": "txt를 chunk JSON으로 변환해 samples/_organized/chunks/ 에 저장.",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder_path": {"type": "string"},
                    "txt_file": {"type": "string"},
                    "chunk_size": {"type": "integer"},
                    "overlap": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_txt_similarity",
            "description": "txt 파일 간 Jaccard 유사도(공통 토큰 비율)를 쌍별로 계산.",
            "parameters": {
                "type": "object",
                "properties": {"folder_path": {"type": "string", "description": "기본값 _organized/txt"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "group_by_similarity",
            "description": "유사도가 threshold 이상인 txt를 같은 그룹으로 묶음.",
            "parameters": {
                "type": "object",
                "properties": {
                    "similarity_threshold": {
                        "type": "number",
                        "description": "0~1, 기본 0.08. 높을수록 그룹이 잘게 나뉨.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_group_folders_and_copy_pdfs",
            "description": "그룹명으로 폴더를 만들고 PDF 복사본을 저장. groups=[{group_name, txt_files}]",
            "parameters": {
                "type": "object",
                "properties": {
                    "groups": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "group_name": {"type": "string"},
                                "txt_files": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                            },
                            "required": ["group_name", "txt_files"],
                        },
                    },
                },
                "required": ["groups"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "convert_pdfs_to_txt": convert_pdfs_to_txt,
    "convert_txt_to_chunks": convert_txt_to_chunks,
    "compute_txt_similarity": compute_txt_similarity,
    "group_by_similarity": group_by_similarity,
    "create_group_folders_and_copy_pdfs": create_group_folders_and_copy_pdfs,
}

AGENT_SYSTEM = """
너는 samples 폴더 PDF 유사도 기반 정리 Agent입니다.

작업 순서 (반드시 이 순서):
1. convert_pdfs_to_txt — PDF → txt
2. convert_txt_to_chunks — txt → chunk (RAG 준비)
3. compute_txt_similarity — txt 쌍별 유사도 계산
4. group_by_similarity — 유사도로 그룹 생성 (suggested_name 참고)
5. create_group_folders_and_copy_pdfs — 그룹명 폴더 생성 + PDF 복사
   - groups 인자: [{"group_name": "...", "txt_files": ["a.txt", ...]}, ...]
   - group_name은 suggested_name을 다듬어 사용

원본 PDF는 이동하지 않고 복사만 합니다.
답변은 한국어로, 그룹 수·폴더 경로·파일 수를 요약하세요.
""".strip()


def run_agent(question: str, max_rounds: int = 12) -> str:
    messages = [
        {"role": "system", "content": AGENT_SYSTEM},
        {"role": "user", "content": question},
    ]
    for _ in range(max_rounds):
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.1,
            messages=messages,
            tools=AGENT_TOOLS,
        )
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content or ""

        messages.append(msg.model_dump(exclude_none=True))
        for tc in msg.tool_calls:
            fn = tc.function.name
            args = json.loads(tc.function.arguments or "{}")
            result = TOOL_FUNCTIONS[fn](**args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })
    return "tool 호출 최대 횟수 초과"


def run_pipeline(
    folder_path: str = "samples",
    similarity_threshold: float = 0.08,
) -> str:
    """API 없이 5개 Tool을 순서대로 실행 (테스트용)."""
    convert_pdfs_to_txt(folder_path)
    convert_txt_to_chunks()
    compute_txt_similarity()
    groups_data = json.loads(group_by_similarity(similarity_threshold))
    groups = [
        {"group_name": g["suggested_name"], "txt_files": g["txt_files"]}
        for g in groups_data["groups"]
    ]
    return create_group_folders_and_copy_pdfs(groups)


if __name__ == "__main__":
    print(run_pipeline())

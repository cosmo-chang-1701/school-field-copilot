#!/usr/bin/env python3
"""公開檢核：掃描工作樹與 git 歷史，找出不可公開的內容。只用標準函式庫，不連網。

結束碼：0 通過、1 有發現、2 無法檢查。輸出只含規則名稱與位置，不印出命中的內容。
"""

import argparse
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Iterable
from pathlib import Path

# ---------------------------------------------------------------------------
# 允許清單：所有例外集中於此，每項註明理由。
# ---------------------------------------------------------------------------

# 本專案與三個允許連結的公開專案。只比對專案名稱，避免在 repo 內寫入帳號名稱。
ALLOWED_PROJECTS = frozenset(
    {"school-field-copilot", "spec-ops-pipeline", "nexus-seeker", "sc-translation-pack"}
)
# 套件鎖定檔由工具產生，含大量第三方套件網址；僅免除連結規則。
LINK_EXEMPT_FILES = frozenset({"frontend/package-lock.json"})
# 容器與 CI 的服務帳號家目錄，不是任何人的個人目錄。
SERVICE_HOMES = frozenset({"app", "appuser", "node", "runner"})
# 保留供文件與測試使用的網域（RFC 2606）。
RESERVED_DOMAIN = re.compile(r"(?:^|\.)(?:example(?:\.[a-z]+)+|[a-z0-9-]+\.(?:example|test|invalid))$")
# 不收信的寄件位址，不屬於個資。
NOREPLY_LOCALS = frozenset({"noreply", "no-reply"})
NOREPLY_DOMAIN = "users.noreply.github.com"
# SSH 遠端網址的固定帳號，形似信箱但不是。
SSH_ADDRESSES = frozenset({"git@github.com", "git@gitlab.com"})
# 「icon@2x.png」這類資源檔名形似信箱。
ASSET_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
# 範例環境檔只放變數名稱與示範值。
ALLOWED_FILENAMES = frozenset({".env.example"})
# 虛構校名。
FICTIONAL_SCHOOLS = ("山海示範",)
# 字尾前面是下列字詞時是一般用語，不是校名。可能出現在地名或校名結尾的字只以完整詞組豁免。
GENERIC_PREFIXES = (
    *"的各該某是或與及讀考較最擴於對依讓被並且若但凡供我稱",  # 不會出現在校名結尾的指稱與虛詞
    "我國", "本國", "民國", "主管", "適用", "依照", "按照", "比照", "參照", "遵照", "依據", "根據",
    "一般", "各級", "公立", "私立", "國立", "附設",  # 學校類別
    "全國", "全臺", "全台", "本市", "本縣", "全市", "全縣", "各市", "各縣", "縣市", "華民",
    "國小和", "國中和", "高中和", "小學和", "中學和", "大學和",
    "一所", "兩所", "每所", "各所", "幾所", "多所", "這所", "那所",
    "注重", "著重", "看重", "偏重",
    "考上", "升上", "要上", "想上", "能上", "去上", "以上", "線上",
    "校外", "國外", "海外", "另外", "此外", "以外", "對外",
    "參加", "增加",
    "直升", "晉升", "要升", "想升", "生升",
    "經由", "藉由", "可由", "應由", "須由", "改由", "並由", "均由",
    "以提", "可提", "能提", "並提", "來提", "為提", "要提", "需提", "應提", "幅提", "步提", "力提",
    "位在", "就在", "是在", "都在", "仍在", "正在", "所在", "就念", "要念", "想念",
    "尤其", "相當", "應當", "參加本", "歡迎本",
)
# 學校類別詞：前面沒有接名稱時才是一般用語（接在名稱後面仍是校名）。
SCHOOL_KINDS = ("非營利", "完全")
BEFORE_KIND = ("設置", "設立", "辦理", "推動", "增設", "委託")
# 下列字只有獨立出現（前面不是中文字）時才是一般用語。
STANDALONE_GENERIC = frozenset("由升提上向至在念從其當所")
# 指稱詞：獨立出現，或前面是虛詞時，才是一般用語。
DETERMINERS = frozenset("本全貴")
FUNCTION_CHARS = frozenset("在於為向由請使讓到對及與或和是將依就以供非含適若如經而但並且的了有給跟同按照屬係即")
# 主管機關字尾前的動詞與介詞。
BEFORE_AGENCY = frozenset("向報送由至知呈函請經受")
# 特定字尾前的一般用語，例如「子女」「協商」「大家」。
GENERIC_BEFORE_SUFFIX = {
    "女中": frozenset("子婦少男兒性孫幼士青"),
    "商工": frozenset("協廠招磋洽電智"),
    "家商": frozenset("大兩一二三每各這那幾多店廠全到回"),
}
# 大學內部的學院類別，獨立出現時不是校名。
DISCIPLINES = frozenset("文理工商法醫農")

# ---------------------------------------------------------------------------
# 規則
# ---------------------------------------------------------------------------

Matcher = Callable[[str], bool]


def _regex(pattern: str, accept: Callable[[re.Match[str]], bool] | None = None) -> Matcher:
    compiled = re.compile(pattern)

    def match(line: str) -> bool:
        return any(accept is None or accept(found) for found in compiled.finditer(line))

    return match


def _any_of(*matchers: Matcher) -> Matcher:
    return lambda line: any(matcher(line) for matcher in matchers)


def _personal_home(found: re.Match[str]) -> bool:
    return found["user"] not in SERVICE_HOMES


def _real_email(found: re.Match[str]) -> bool:
    local, domain = found["local"].lower(), found["domain"].lower()
    return not (
        local in NOREPLY_LOCALS
        or domain == NOREPLY_DOMAIN
        or RESERVED_DOMAIN.search(domain)
        or f"{local}@{domain}" in SSH_ADDRESSES
        or domain.endswith(ASSET_SUFFIXES)
    )


# 身分證字母依代碼 10 起的順序排列。
_ID_LETTERS = "ABCDEFGHJKLMNPQRSTUVXYWZIO"


def _valid_national_id(found: re.Match[str]) -> bool:
    text = found[0]
    code = _ID_LETTERS.index(text[0]) + 10
    digits = [int(char) for char in text[1:]]
    total = code // 10 + code % 10 * 9 + digits[-1]
    total += sum(digit * weight for digit, weight in zip(digits[:-1], range(8, 0, -1)))
    return total % 10 == 0


def _is_chinese(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff"


def _standalone(prior: str) -> bool:
    return not prior or not _is_chinese(prior[-1])


def _school_name(found: re.Match[str]) -> bool:
    suffix = found[0]
    before = found.string[: found.start()]
    # 前面沒有中文字時是通稱（例如行首的「國民小學」）。
    if _standalone(before):
        return False
    prior, last = before[:-1], before[-1]
    for kind in SCHOOL_KINDS:
        if before.endswith(kind):
            lead = before.removesuffix(kind)
            return not (
                _standalone(lead)
                or lead[-1] in FUNCTION_CHARS
                or lead.endswith(GENERIC_PREFIXES + BEFORE_KIND)
            )
    if before.endswith(GENERIC_PREFIXES + FICTIONAL_SCHOOLS):
        return False
    if last in STANDALONE_GENERIC and _standalone(prior):
        return False
    if last in DETERMINERS and (_standalone(prior) or prior[-1] in FUNCTION_CHARS):
        return False
    if suffix.startswith("教育") and last in BEFORE_AGENCY:
        return False
    if last in GENERIC_BEFORE_SUFFIX.get(suffix, ()):
        return False
    if suffix == "學院" and last in DISCIPLINES:
        return not (_standalone(prior) or prior[-1] in FUNCTION_CHARS)
    if suffix == "小學" and last == "從":
        return False
    if suffix == "小學" and last == "中":  # 「中小學」接在名稱後面時仍是校名
        return not (
            _standalone(prior)
            or prior[-1] in FUNCTION_CHARS | {"國", "高"}
            or prior.endswith(GENERIC_PREFIXES)
        )
    # 「全國小學」「全國中小」
    following = found.string[found.end() : found.end() + 1]
    return not (suffix.startswith("國") and last == "全" and following and following in "學小")


def _foreign_project(found: re.Match[str]) -> bool:
    name = found["name"].rstrip(".").removesuffix(".git")
    return name.lower() not in ALLOWED_PROJECTS


_SECRET_NAME = r"(?i:key|secret|token|password|passwd)"
# 屬性存取（settings.x_y）與以底線串接的變數、常數名稱；JWT 以 eyJ 開頭，不在此列。
CODE_REFERENCE = re.compile(
    r"(?!eyJ)(?:[a-z_][a-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+"
    r"|[a-z][a-z0-9]*(?:_[a-z0-9]+)+|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)"
)


def _literal_value(found: re.Match[str]) -> bool:
    value = found["value"]
    # 很長且含數字的分段是隨機字串，不是名稱。
    if any(len(part) >= 20 and any(char.isdigit() for char in part) for part in value.split("_")):
        return True
    return not CODE_REFERENCE.fullmatch(value)

RULES: dict[str, Matcher] = {
    "private-key": _regex(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    "aws-key": _regex(r"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])"),
    "github-token": _regex(r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50}"),
    "slack-token": _regex(
        r"xox[abeoprs]-[A-Za-z0-9-]{10}|hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/\w+"
    ),
    "google-key": _regex(r"AIza[0-9A-Za-z_-]{35}"),
    "sk-key": _regex(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20}"),
    "secret-literal": _any_of(
        # 引號字串：name = "..."、"name": "..."、name: str = "..."
        _regex(
            _SECRET_NAME + r"[A-Za-z0-9_]*[\"']?\s*(?::\s*[A-Za-z_][\w\[\] |.]*)?"
            r"(?::=|[:=])\s*[bf]?[\"'][!#-&(-;=?-z|~]{16,}[\"']"
        ),
        # 環境檔與 YAML 的無引號值；要求含數字，且不是程式中的名稱參照。
        _regex(
            r"^\s*(?:-\s+|export\s+|ENV\s+)?[A-Za-z0-9_.-]*" + _SECRET_NAME
            + r"(?:_(?i:base|v?\d+|prod|dev|test))*\s*[:=]\s*(?P<value>(?=[^\s\"'$<{(\[]*\d)[^\s\"'$<{(\[#,;][^\s\"'$<{(\[,;]{15,})"
            r"(?:\s+#.*)?\s*$",
            _literal_value,
        ),
    ),
    "home-path": _any_of(
        # 前面可接編譯器選項（-I、-L）或 Git Bash 的磁碟代號（/c）。
        _regex(
            r"(?<![A-Za-z0-9._~-])(?:-[A-Za-z]|/[a-z])?/(?:home|Users)/"
            r"(?P<user>[A-Za-z0-9_][A-Za-z0-9._-]*)",
            _personal_home,
        ),
        _regex(r"(?i)(?<![a-z])[a-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)(?!Public\b)[^\\/\s\"'<>%$*{]+"),
        _regex(r"(?<![A-Za-z0-9._~-])(?:-[A-Za-z])?/mnt/[a-z]/[^\s\"'<>$*{]"),
    ),
    "email": _regex(
        r"(?<![A-Za-z0-9._%+-])(?P<local>[A-Za-z0-9._%+-]+)@"
        r"(?P<domain>(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})",
        _real_email,
    ),
    "tw-mobile": _regex(
        r"(?<![A-Za-z0-9.])(?:09\d{2}|\+886[- ]?9\d{2})[- ]?\d{3}[- ]?\d{3}(?![A-Za-z0-9])"
    ),
    "tw-national-id": _regex(
        r"(?<![A-Za-z0-9])[A-Z][1289]\d{8}(?![A-Za-z0-9])", _valid_national_id
    ),
    "school-name": _regex(
        # 不以 lookbehind 要求前面有中文字，否則通稱會從詞中間命中短字尾。
        r"(?:國民中小[學]|國民小[學]|國民中[學]"
        r"|高級中等學[校]|高級[工商農海事水產家藝護醫業]{0,8}職業學[校]|高級中[學]"
        r"|實驗學[校]|特殊教育學[校]|專科學[校]|幼兒[園]|學[院](?![校士])"
        r"|國小|國中|高中|高職|小學(?!習)|中學(?!習|生(?![命物醫態]))|大學(?!習|生(?![命物醫態]))"
        r"|高工(?![作資時程具])|高商(?![品業標量])|商工(?![作程具廠會業量時])|家商(?![量議品店家業])"
        r"|附中(?![文英央心間])|女中(?![文心央間])|教育局|教育處)",
        _school_name,
    ),
    "project-link": _regex(
        r"(?i)(?<![\w.-])(?:www\.)?(?:github\.com|gitlab\.com|raw\.githubusercontent\.com)"
        r"(?::\d+)?[/:][\w.-]+/(?P<name>[\w.-]+)",
        _foreign_project,
    ),
}

FORBIDDEN_NAME = re.compile(
    r"(?i)(?:^\.env(?:\..*)?|\.env"
    r"|\.(?:db|sqlite3?)(?:-wal|-shm|-journal)?"
    r"|\.(?:pem|key|p12|pfx|jks|keystore|ppk)|^id_(?:rsa|dsa|ecdsa|ed25519)"
    r"|\.(?:onnx|gguf|safetensors|pt|pth|ckpt|h5|pkl|bin))$"
)


class CheckError(Exception):
    """無法完成檢查。訊息不可包含檔案內容。"""


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


class Scanner:
    def __init__(self, terms: list[tuple[int, str]]) -> None:
        self.terms = terms
        self.findings: set[tuple[str, str]] = set()

    def rules_for(self, line: str, path: str | None) -> list[str]:
        hits = [
            name
            for name, matches in RULES.items()
            if not (name == "project-link" and path in LINK_EXEMPT_FILES) and matches(line)
        ]
        if self.terms:
            folded = normalize(line)
            hits += [f"private-term#{number}" for number, term in self.terms if term in folded]
        return hits

    def label(self, path: str) -> str:
        """檔名本身含命中內容時不可印出。"""
        if self.rules_for(path, None):
            return "<檔名已遮蔽>"
        return "".join(char if char.isprintable() else "?" for char in path)

    def add(self, rule: str, location: str) -> None:
        self.findings.add((location, rule))

    def name(self, path: str, prefix: str) -> None:
        location = f"{prefix}{self.label(path)}"
        base = path.rstrip("/").rsplit("/", 1)[-1]
        if base not in ALLOWED_FILENAMES and FORBIDDEN_NAME.search(base):
            self.add("forbidden-file", location)
        for rule in self.rules_for(path, None):
            self.add(rule, f"{location}（檔名）")

    def lines(self, data: bytes, path: str | None, location: Callable[[int], str]) -> None:
        # 移除 NUL，讓 UTF-16 與二進位檔中的 ASCII 內容仍可比對。
        for number, raw in enumerate(data.replace(b"\0", b"").split(b"\n"), 1):
            for rule in self.rules_for(raw.decode("utf-8", "replace"), path):
                self.add(rule, location(number))


def git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    environment = {
        key: value for key, value in os.environ.items() if key not in ("GIT_DIR", "GIT_WORK_TREE")
    }
    command = [
        "git", "--no-replace-objects", "-C", str(repo),
        "-c", "core.quotePath=false", "-c", "i18n.logOutputEncoding=UTF-8",
        "-c", "log.showRoot=true", *args,
    ]
    result = subprocess.run(command, capture_output=True, input=stdin, env=environment, check=False)
    if result.returncode != 0:
        raise CheckError(f"git {args[0]} 執行失敗（--repo 是否為完整的 git repo？）")
    return result.stdout


def text_of(data: bytes) -> str:
    return data.decode("utf-8", "surrogateescape")


_ESCAPES = dict(zip(b"abtnvfr", b"\a\b\t\n\v\f\r"))


def unquote(quoted: bytes) -> bytes:
    """還原 git 以雙引號包住的 C 風格路徑。"""

    def decode(found: re.Match[bytes]) -> bytes:
        code = found[1]
        if len(code) == 3:
            return bytes([int(code, 8)])
        return bytes([_ESCAPES.get(code[0], code[0])])

    return re.sub(rb"\\([0-7]{3}|.)", decode, quoted[1:-1])


def scan_worktree(repo: Path, scanner: Scanner) -> None:
    listing = git(repo, "ls-files", "-z", "-co", "--exclude-standard")
    for path in sorted({text_of(item) for item in listing.split(b"\0") if item}):
        file = repo / path
        data = worktree_data(file)
        if data is None:
            # 已刪除但仍在索引（由暫存區檢查涵蓋），或子模組目錄。
            if file.exists():
                scanner.name(path, "")
            continue
        scanner.name(path, "")
        label = scanner.label(path)
        scanner.lines(data, path, lambda number, label=label: f"{label}:{number}")


def worktree_data(file: Path) -> bytes | None:
    if file.is_symlink():
        return os.fsencode(os.readlink(file))
    return file.read_bytes() if file.is_file() else None


def scan_index(repo: Path, scanner: Scanner) -> None:
    """暫存區與工作樹不同的內容（含已 add 後刪除或改掉的檔案）。"""
    entries = []
    for item in filter(None, git(repo, "ls-files", "-s", "-z").split(b"\0")):
        meta, _, name = item.partition(b"\t")
        mode, blob, _ = meta.split()
        if mode != b"160000":  # 子模組沒有內容
            entries.append((blob, text_of(name)))
    output = git(repo, "cat-file", "--batch", stdin=b"".join(blob + b"\n" for blob, _ in entries))
    offset = 0
    for blob, path in entries:
        end = output.index(b"\n", offset)
        header = output[offset:end].split()
        if len(header) != 3:
            raise CheckError("暫存區的物件讀取失敗")
        size = int(header[2])
        data = output[end + 1 : end + 1 + size]
        offset = end + size + 2
        current = worktree_data(repo / path)
        if data == current:
            continue
        if current is None:
            scanner.name(path, "<暫存區> ")
        label = scanner.label(path)
        scanner.lines(data, path, lambda number, label=label: f"<暫存區> {label}:{number}")


def history_revisions(repo: Path) -> list[str]:
    try:
        git(repo, "rev-parse", "--verify", "-q", "HEAD")
    except CheckError:
        return ["--all"]  # 尚無任何 commit
    return ["--all", "HEAD"]


def scan_messages(repo: Path, revisions: list[str], scanner: Scanner) -> None:
    output = git(repo, "log", "-z", "--no-show-signature", "--format=%h%n%B", *revisions, "--")
    for record in filter(None, output.split(b"\0")):
        commit, _, message = record.partition(b"\n")
        short = commit.decode("ascii")
        scanner.lines(message, None, lambda number, short=short: f"{short} <commit 訊息>:{number}")
    tags = git(repo, "for-each-ref", "--format=%(objecttype) %(objectname:short)", "refs/tags")
    for entry in tags.decode("ascii").splitlines():
        kind, short = entry.split()
        if kind == "tag":
            body = git(repo, "cat-file", "tag", short).partition(b"\n\n")[2]
            scanner.lines(body, None, lambda number, short=short: f"{short} <tag 訊息>:{number}")


# 合併 commit 用 combined diff：只看與所有父 commit 都不同的內容（例如解衝突時新增的）。
_LOG_DIFF = ("--no-show-signature", "--no-renames", "--diff-merges=combined", "--no-color")


def scan_history_names(repo: Path, revisions: list[str], scanner: Scanner) -> None:
    output = git(
        repo, "log", "-z", *_LOG_DIFF, "--name-only", "--diff-filter=d",
        "--format=%x01%h", *revisions, "--",
    )
    commit = ""
    for item in output.split(b"\0"):
        item = item.lstrip(b"\n")
        if item.startswith(b"\x01"):
            header, _, item = item[1:].partition(b"\n")
            commit = header.decode("ascii")
        if item:
            scanner.name(text_of(item), f"{commit} ")


def scan_history_lines(repo: Path, revisions: list[str], scanner: Scanner) -> None:
    output = git(
        repo, "log", *_LOG_DIFF, "-p", "-U0", "--text", "--no-textconv", "--no-ext-diff",
        "--src-prefix=a/", "--dst-prefix=b/", "--format=%x01%h", *revisions, "--",
    )
    commit, path, label, parents = "", "", "", 0
    for line in output.split(b"\n"):
        if line.startswith(b"\x01"):
            commit, parents = line[1:].decode("ascii"), 0
        elif line.startswith(b"diff --"):
            parents = 0
        elif line.startswith(b"@@"):
            parents = len(line) - len(line.lstrip(b"@")) - 1
        elif parents == 0:
            # 檔頭區：此時的「+++」是檔名，不是新增行。
            if line.startswith(b"+++ b/"):
                path = text_of(line[6:].removesuffix(b"\t"))
                label = scanner.label(path)
            elif line.startswith(b'+++ "'):
                path = text_of(unquote(line[4:].removesuffix(b"\t"))[2:])  # 去掉 b/
                label = scanner.label(path)
        elif line[:parents] == b"+" * parents:
            scanner.lines(line[parents:], path, lambda _, at=f"{commit} {label}": at)


def load_terms(file: Path, repo: Path) -> list[tuple[int, str]]:
    if file.resolve().is_relative_to(repo):
        raise CheckError("--terms 檔案必須放在 repo 之外")
    try:
        content = file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise CheckError("無法讀取 --terms 檔案（需為 UTF-8 文字檔）") from error
    terms = [
        (number, normalize(line.strip()))
        for number, line in enumerate(content.split("\n"), 1)
        if line.strip()
    ]
    if not terms:
        raise CheckError("--terms 檔案沒有任何詞彙")
    return terms


def check(repo: Path, terms_file: Path | None) -> Iterable[tuple[str, str]]:
    if not repo.is_dir():
        raise CheckError("--repo 不是目錄")
    root = Path(text_of(git(repo, "rev-parse", "--show-toplevel").removesuffix(b"\n"))).resolve()
    if git(root, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise CheckError("這是 shallow clone，需要完整歷史（git fetch --unshallow 或 fetch-depth: 0）")
    scanner = Scanner(load_terms(terms_file, root) if terms_file else [])
    scan_worktree(root, scanner)
    scan_index(root, scanner)
    revisions = history_revisions(root)
    scan_messages(root, revisions, scanner)
    scan_history_names(root, revisions, scanner)
    scan_history_lines(root, revisions, scanner)
    return sorted(scanner.findings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="檢查工作樹與 git 歷史是否含不可公開的內容")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--terms", type=Path, help="repo 外的私人詞彙檔，一行一個")
    args = parser.parse_args(argv)
    try:
        findings = list(check(args.repo, args.terms))
        for location, rule in findings:
            print(f"{rule}\t{location}".encode("utf-8", "replace").decode("utf-8"))
    except CheckError as error:
        print(f"無法檢查：{error}", file=sys.stderr)
        return 2
    except Exception as error:  # 任何內部錯誤都不可被當成通過；不印訊息以免外洩內容。
        print(f"無法檢查：內部錯誤 {type(error).__name__}", file=sys.stderr)
        return 2
    if findings:
        print(f"公開檢核未通過：{len(findings)} 筆發現")
        return 1
    print("公開檢核通過")
    return 0


if __name__ == "__main__":
    sys.exit(main())

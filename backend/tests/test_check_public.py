"""公開檢核腳本的測試。樣本一律用字串拼接，避免本檔被自己的規則命中。"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_public.py"
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ENV.pop("GIT_DIR", None)
ENV.pop("GIT_WORK_TREE", None)


def _git(repo: Path, *args: str) -> str:
    command = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org"]
    result = subprocess.run(
        [*command, *args], env=ENV, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _write(repo: Path, name: str, content: str | bytes) -> None:
    file = repo / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(content.encode() if isinstance(content, str) else content)


def _commit(repo: Path, message: str = "c") -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message, "--allow-empty")
    return _git(repo, "log", "-1", "--format=%h")


def _check(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT), "--repo", str(repo), *args],
        env=ENV, capture_output=True, text=True, check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q", "-b", "main")
    return path


A36 = "a1" * 18
HITS = {
    "private-key": ["-----BEGIN " + "PRIVATE KEY-----", "-----BEGIN RSA " + "PRIVATE KEY-----"],
    "aws-key": ["AKI" + "A" + "B2" * 8],
    "github-token": ["gh" + "p_" + A36, "github" + "_pat_" + "a" * 60],
    "slack-token": ["xox" + "b-1234567890-abc", "hooks.slack" + ".com/services/T01/B02/abc"],
    "google-key": ["AI" + "za" + "b" * 35],
    "sk-key": ["s" + "k-" + A36, "s" + "k-proj-" + A36],
    "secret-literal": [
        "api_key" + ' = "' + A36 + '"',
        '"pass' + 'word": "' + A36 + '"',
        "API_TOKEN" + ": str = '" + A36 + "'",
        "CLIENT_SECRET" + "=" + A36,
        "pass" + "word: " + A36,
        "  db_pass" + "word: hunter2hunter2hunter2",
        "api_" + "key=" + A36,
        "API_TO" + "KEN=eyJhbGci0.eyJzdWIi1.c2lnbmF0dXJl",
        "to" + "ken: " + A36 + "  # local",
        "SECRET_" + "KEY_BASE=" + A36,
        "API_" + "KEY_2: " + A36,
        "api_" + "key=sk_live_" + A36,
    ],
    "home-path": [
        "/ho" + "me/someone/x",
        "file:///Us" + "ers/someone",
        "C:\\Us" + "ers\\someone\\a",
        "C:\\\\Us" + "ers\\\\someone",
        "/mn" + "t/c/work",
        "/c/Us" + "ers/someone/a",
        "gcc -I/ho" + "me/someone/include",
        "-L/mn" + "t/d/lib",
    ],
    "email": ["someone" + "@" + "mail.net", "mailto:a.b" + "@" + "corp.com.tw"],
    "tw-mobile": ["09" + "12345678", "09" + "12-345-678", "+886 " + "912 345 678"],
    "tw-national-id": ["A" + "123456789"],
    "school-name": [
        "測試" + "國小",
        "甲乙市立甲乙高級" + "中學",
        "甲乙" + "國中",
        "甲丙" + "大學",
        "甲乙市" + "教育局",
        "甲乙中" + "國小",
        "甲乙民" + "高中",
        "甲乙和" + "國中",
        "甲乙重" + "國小",
        "甲上" + "國小",
        "甲中" + "國小",
        "甲本" + "國小",
        "甲外" + "國小",
        "甲全" + "國小",
        "甲加" + "國小",
        "甲升" + "國小",
        "甲由" + "國小",
        "甲提" + "高中",
        "甲乙由上" + "國中",
        "甲貴" + "國小",
        "甲念" + "國小",
        "甲乙國民中" + "小學",
        "甲乙高級中等" + "學校",
        "甲乙高級工業職業" + "學校",
        "甲乙大" + "學生命科學系",
        "甲乙專科" + "學校",
        "甲乙學" + "院",
        "甲乙理工學" + "院",
        "甲乙高" + "工",
        "甲乙高" + "商",
        "甲乙商" + "工",
        "甲乙家" + "商",
        "甲乙附" + "中",
        "甲乙女" + "中",
        "甲乙幼兒" + "園",
        "甲乙中" + "小學",
        "甲乙國民" + "小學",
        "甲乙國民" + "中學",
        "甲乙高級" + "中學",
        "甲乙非營利幼兒" + "園",
        "甲乙完全" + "中學",
    ],
    "project-link": [
        "https://git" + "hub.com/someone/other-repo",
        "git@git" + "lab.com:group/other.git",
        "https://raw.git" + "hubusercontent.com/a/b/main/c",
    ],
}
MISSES = {
    "private-key": ["-----BEGIN PUBLIC KEY-----"],
    "aws-key": ["AKIA", "XAKI" + "A" + "B2" * 8],
    "github-token": ["ghp_short"],
    "slack-token": ["xoxo"],
    "google-key": ["AIza-short"],
    "sk-key": ["task-" + "a" * 30, "sk-short"],
    "secret-literal": [
        'api_key = "test-key"',
        'api_key = os.environ.get("LLM_API_KEY")',
        "LLM_API_KEY=",
        "API_KEY=${API_KEY_FROM_ENVIRONMENT_1}",
        "max_tokens = settings.maximum_tokens_value",
        "api_" + "key = settings.x_y",
        "to" + "ken = config.oauth2_client_value",
        "pass" + "word = load_password_from_vault_v2",
        "API_" + "KEY=DEFAULT_API_KEY_V2_NAME",
        "pass" + "word: string # 16 characters at least 1",
        "    key=value1234567890abcdef,",
    ],
    "home-path": [
        "/path/to/project",
        "/ho" + "me/<user>/x",
        "/ho" + "me/$USER/x",
        "/ho" + "me/appuser/data",
        "https://site.example.org/ho" + "me/page",
        "C:\\Us" + "ers\\<name>",
    ],
    "email": [
        "someone@example.org",
        "a@mail.example.com",
        "noreply" + "@" + "anthropic.com",
        "1+u@users.noreply.github.com",
        "icon" + "@" + "2x.png",
        "react@18.2.0",
    ],
    "tw-mobile": ["0.09" + "12345678", "1709" + "123456789", "a09" + "12345678"],
    "tw-national-id": ["A" + "123456788", "AB" + "123456789"],
    "school-name": [
        "山海示範" + "國小",
        "本" + "高中",
        "全" + "國中小",
        "提" + "高中文能力",
        "擴" + "大學習",
        "國小",
        "給學校教師",
        "中" + "小學",
        "公立" + "國小",
        "國小和" + "國中",
        "中華民" + "國中部",
        "注重" + "高中階段",
        "考上" + "大學",
        "於本" + "國小",
        "校外" + "高中",
        "參加" + "大學博覽會",
        "學生升" + "國中",
        "經由" + "教育局",
        "以提" + "高中文能力",
        "函報" + "教育局",
        "向" + "教育局",
        "全國" + "小學",
        "各級中" + "小學",
        "服務於中" + "小學",
        "他從" + "小學鋼琴",
        "提高" + "工作效率",
        "提高" + "商品價格",
        "協商" + "工作",
        "大家" + "商量",
        "子女" + "中有人",
        "隨信附" + "中文版",
        "商學" + "院",
        "留學" + "院校",
        "公立幼兒" + "園",
        "擔任大" + "學生輔導員",
        "國民" + "小學",
        "國民" + "中學",
        "國民中" + "小學",
        "高級" + "中學",
        "國民" + "小學及國民" + "中學",
        "。高級" + "中學應辦理",
        "- 國民中" + "小學",
        "適用於" + "國小",
        "就讀於" + "高中",
        "對" + "國中生",
        "依教" + "育局規定",
        "我" + "國中小學",
        "讓" + "高中生參加",
        "被" + "大學錄取",
        "非營利幼兒" + "園",
        "設置非營利幼兒" + "園",
        "公立完全" + "中學",
    ],
    "project-link": [
        "https://git" + "hub.com/someone/nexus-seeker",
        "https://git" + "hub.com/someone/school-field-copilot.git",
        "https://docs.git" + "hub.com/en/actions",
        "https://git" + "hub.com/someone",
    ],
}


@pytest.mark.parametrize(
    ("rule", "sample"), [(rule, sample) for rule, samples in HITS.items() for sample in samples]
)
def test_rule_hit(repo: Path, rule: str, sample: str) -> None:
    _write(repo, "a.txt", f"first\n{sample}\n")
    result = _check(repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"{rule}\ta.txt:2" in result.stdout.splitlines()
    assert sample not in result.stdout + result.stderr


@pytest.mark.parametrize("rule", list(MISSES))
def test_rule_miss(repo: Path, rule: str) -> None:
    _write(repo, "a.txt", "\n".join(MISSES[rule]))
    _commit(repo)
    result = _check(repo)
    assert result.returncode == 0, result.stdout + result.stderr


def test_regulation_text_is_not_a_hit(repo: Path) -> None:
    text = [
        "本辦法依國民教育法及高級中等教育法訂定之。",
        "本辦法適用於國民" + "小學及國民" + "中學。",
        "國民中" + "小學應依本辦法辦理；高級" + "中學得準用之。",
        "高級中等以下學校及幼兒" + "園，由各該主管教" + "育局督導。",
        "本法所稱學校，指公立及私立國民中" + "小學、高級中等" + "學校。",
        "我" + "國中小學學生就讀於" + "高中前，依教" + "育局規定辦理。",
        "對於" + "大學及專科" + "學校之學生，亦同。",
        "特殊教育" + "學校、完全" + "中學及非營利幼兒" + "園，依其規定。",
    ]
    _write(repo, "law.md", "\n".join(text))
    result = _check(repo)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "name",
    [".env", ".env.local", "prod.env", "data/app.db", "a.sqlite3", "a.db-wal", "id_rsa",
     "cert.pem", "model.onnx"],
)
def test_forbidden_filename(repo: Path, name: str) -> None:
    _write(repo, name, "x")
    result = _check(repo)
    assert result.returncode == 1
    assert f"forbidden-file\t{name}" in result.stdout.splitlines()


def test_allowed_filenames(repo: Path) -> None:
    for name in (".env.example", "db.py", "environment.ts", "keys.md"):
        _write(repo, name, "x")
    _commit(repo)
    assert _check(repo).returncode == 0


def test_ignored_file_is_not_checked(repo: Path) -> None:
    _write(repo, ".gitignore", ".env\n")
    _write(repo, ".env", HITS["email"][0])
    assert _check(repo).returncode == 0


def test_lock_file_is_exempt_only_from_link_rule(repo: Path) -> None:
    lock = "frontend/package-lock.json"
    _write(repo, lock, HITS["project-link"][0])
    _commit(repo)
    assert _check(repo).returncode == 0
    _write(repo, lock, HITS["email"][0])
    result = _check(repo)
    assert result.returncode == 1
    assert f"email\t{lock}:1" in result.stdout


def test_history_keeps_removed_content_and_names(repo: Path) -> None:
    _write(repo, "dir with space/b.py", "ok\n" + HITS["github-token"][0])
    _write(repo, "old.db", "x")
    added = _commit(repo)
    (repo / "dir with space/b.py").unlink()
    (repo / "old.db").unlink()
    removed = _commit(repo)
    result = _check(repo)
    assert result.returncode == 1
    lines = result.stdout.splitlines()
    assert f"github-token\t{added} dir with space/b.py" in lines
    assert f"forbidden-file\t{added} old.db" in lines
    assert removed not in result.stdout
    assert A36 not in result.stdout


@pytest.mark.parametrize("has_head", [False, True])
@pytest.mark.parametrize("change", ["delete", "edit"])
def test_index_is_checked(repo: Path, has_head: bool, change: str) -> None:
    if has_head:
        _commit(repo)
    _write(repo, "a.txt", HITS["email"][0])
    _write(repo, "staged.db", "x")
    _git(repo, "add", "-A")
    if change == "delete":
        (repo / "a.txt").unlink()
        (repo / "staged.db").unlink()
    else:
        _write(repo, "a.txt", "clean")
    result = _check(repo)
    assert result.returncode == 1, result.stderr
    assert "email\t<暫存區> a.txt:1" in result.stdout.splitlines()
    assert "forbidden-file\t" in result.stdout


def test_root_commit_is_checked_despite_config(repo: Path) -> None:
    _git(repo, "config", "log.showRoot", "false")
    _write(repo, "a.txt", HITS["email"][0])
    root = _commit(repo)
    _write(repo, "a.txt", "clean")
    _commit(repo)
    assert f"email\t{root} a.txt" in _check(repo).stdout


def test_quoted_history_path_is_unquoted_and_masked(repo: Path) -> None:
    plain = 'say "hi"\t.txt'
    secret = '"' + HITS["tw-national-id"][0] + '".txt'
    _write(repo, plain, HITS["email"][0])
    _write(repo, secret, HITS["email"][0])
    commit = _commit(repo)
    (repo / plain).unlink()
    (repo / secret).unlink()
    _commit(repo)
    result = _check(repo)
    assert f'email\t{commit} say "hi"?.txt' in result.stdout.splitlines()
    assert f"email\t{commit} <檔名已遮蔽>" in result.stdout.splitlines()
    assert HITS["tw-national-id"][0] not in result.stdout


def test_history_covers_other_refs(repo: Path) -> None:
    _commit(repo)
    _git(repo, "checkout", "-qb", "side")
    _write(repo, "s.txt", HITS["email"][0])
    side = _commit(repo)
    _git(repo, "checkout", "-q", "main")
    assert f"email\t{side} s.txt" in _check(repo).stdout


def test_history_covers_detached_head(repo: Path) -> None:
    _commit(repo)
    _git(repo, "checkout", "-q", "--detach")
    _write(repo, "d.txt", HITS["email"][0])
    commit = _commit(repo)
    assert f"email\t{commit} d.txt" in _check(repo).stdout


def test_history_covers_merge_resolution(repo: Path) -> None:
    _write(repo, "m.txt", "base\n")
    _commit(repo)
    _git(repo, "checkout", "-qb", "side")
    _write(repo, "other.txt", "side\n")
    _commit(repo)
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    _write(repo, "m.txt", "base\n" + HITS["email"][0] + "\n")
    _write(repo, "merge.db", "x")
    merge = _commit(repo)
    _write(repo, "m.txt", "base\n")
    (repo / "merge.db").unlink()
    _commit(repo)
    lines = _check(repo).stdout.splitlines()
    assert f"email\t{merge} m.txt" in lines
    assert f"forbidden-file\t{merge} merge.db" in lines


def test_commit_and_tag_messages(repo: Path) -> None:
    sample = HITS["email"][0]
    commit = _commit(repo, f"title\n\n{sample}")
    _git(repo, "tag", "-a", "v1", "-m", HITS["tw-mobile"][0])
    result = _check(repo)
    assert result.returncode == 1
    assert f"email\t{commit} <commit 訊息>:3" in result.stdout
    assert "tw-mobile\t" in result.stdout and "<tag 訊息>:1" in result.stdout
    assert sample not in result.stdout


def test_author_metadata_is_not_checked(repo: Path) -> None:
    _git(repo, "-c", f"user.email={HITS['email'][0]}", "commit", "-qm", "c", "--allow-empty",
         f"--author=t <{HITS['email'][0]}>")
    assert _check(repo).returncode == 0


def test_sensitive_filename_is_masked(repo: Path) -> None:
    name = HITS["tw-national-id"][0] + ".txt"
    _write(repo, name, "x")
    _commit(repo)
    result = _check(repo)
    assert result.returncode == 1
    assert "tw-national-id" in result.stdout
    assert name not in result.stdout


def test_terms(repo: Path, tmp_path: Path) -> None:
    terms = tmp_path / "terms.txt"
    terms.write_text("\nSecretName\n另一詞彙\n", encoding="utf-8-sig")
    _write(repo, "a.txt", "about ｓｅｃｒｅｔｎａｍｅ here\n")
    _commit(repo, "另一詞彙")
    assert _check(repo).returncode == 0
    result = _check(repo, "--terms", str(terms))
    assert result.returncode == 1
    assert "private-term#2\ta.txt:1" in result.stdout
    assert "private-term#3\t" in result.stdout
    output = (result.stdout + result.stderr).casefold()
    assert "secretname" not in output and "另一詞彙" not in output


@pytest.mark.parametrize("name", ["missing.txt", "repo/terms.txt", "empty.txt"])
def test_unusable_terms(repo: Path, tmp_path: Path, name: str) -> None:
    _write(repo, "terms.txt", "x\n")
    _write(tmp_path, "empty.txt", "\n  \n")
    assert _check(repo, "--terms", str(tmp_path / name)).returncode == 2


def test_binary_and_non_utf8(repo: Path) -> None:
    sample = HITS["email"][0]
    _write(repo, "bin.dat", b"\x00\xff\xfe\x01" * 100 + b"\n" + sample.encode())
    _write(repo, "big5.txt", "中文內容".encode("big5"))
    _write(repo, "utf16.txt", sample.encode("utf-16"))
    commit = _commit(repo)
    result = _check(repo)
    assert result.returncode == 1, result.stderr
    for name in ("bin.dat", "utf16.txt"):
        assert f"email\t{name}:" in result.stdout
        assert f"email\t{commit} {name}" in result.stdout
    assert "big5.txt" not in result.stdout


def test_symlink_target(repo: Path) -> None:
    os.symlink(HITS["home-path"][0], repo / "link")
    result = _check(repo)
    assert result.returncode == 1
    assert "home-path\tlink:1" in result.stdout


def test_subdirectory_checks_whole_repo(repo: Path) -> None:
    _write(repo, "a.txt", HITS["email"][0])
    _write(repo, "sub/b.txt", "x")
    assert _check(repo / "sub").returncode == 1


def test_shallow_clone(repo: Path, tmp_path: Path) -> None:
    _commit(repo)
    _commit(repo)
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--depth", "1", repo.as_uri(), str(clone))
    result = _check(clone)
    assert result.returncode == 2
    assert "完整歷史" in result.stderr


@pytest.mark.parametrize("name", ["plain", "missing"])
def test_not_a_repo(tmp_path: Path, name: str) -> None:
    (tmp_path / "plain").mkdir()
    result = _check(tmp_path / name)
    assert result.returncode == 2
    assert str(tmp_path) not in result.stderr


def test_broken_object_is_not_a_pass(repo: Path) -> None:
    _write(repo, "a.txt", "x")
    _commit(repo)
    blob = _git(repo, "rev-parse", "HEAD:a.txt")
    (repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
    assert _check(repo).returncode == 2

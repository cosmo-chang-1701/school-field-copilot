"""nginx 設定與後端行為的一致性。"""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

NGINX_CONF = Path(__file__).resolve().parents[2] / "frontend" / "nginx.conf"


@pytest.fixture(scope="module")
def conf() -> str:
    """nginx.conf 內容（去掉註解行）。"""
    lines = NGINX_CONF.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def _body_limit(conf: str) -> int:
    values = re.findall(r"client_max_body_size\s+(\d+)\s*;", conf)
    assert len(values) == 1
    return int(values[0])


def test_body_limit_matches_config(conf):
    assert _body_limit(conf) == config.UPLOAD_MAX_BYTES * 3 + 65_536


def test_body_limit_and_413_match_api(conf):
    """以實際請求確認 API 的上限與錯誤內容和 nginx 相同。"""
    limit = _body_limit(conf)
    client = TestClient(app, base_url="http://localhost")
    # 不存在的路徑：只經過本體大小檢查，不會碰資料庫。
    assert client.post("/api/__limit__", content=b"x" * limit).status_code == 404
    response = client.post("/api/__limit__", content=b"x" * (limit + 1))
    assert response.status_code == 413

    assert re.search(r"error_page\s+413\s+@too_large\s*;", conf)
    bodies = re.findall(r"return\s+413\s+'([^']*)'\s*;", conf)
    assert len(bodies) == 1
    assert json.loads(bodies[0]) == response.json()


def test_resolver_revalidates(conf):
    assert re.search(r"resolver\s+127\.0\.0\.11\s[^;]*\bvalid=10s\b", conf)
    assert re.search(r"proxy_pass\s+\$api_upstream\s*;", conf)


def _host_patterns(conf: str) -> list[re.Pattern[str]]:
    block = re.search(r"map \$http_host \$host_allowed \{(.*?)\n\}", conf, re.S)
    assert block, "缺少 Host 允許清單"
    assert re.search(r"default\s+0\s*;", block[1])
    return [
        re.compile(pattern, re.I if flag else 0)
        for flag, pattern in re.findall(r'"~(\*?)([^"]+)"\s+1\s*;', block[1])
    ]


@pytest.mark.parametrize(
    ("host", "allowed"),
    [
        ("localhost", True),
        ("localhost:8080", True),
        ("127.0.0.1:8080", True),
        ("192.168.1.20", True),
        ("[::1]:8080", True),
        ("[fe80::1]", True),
        ("", False),
        ("evil.example.com", False),
        ("localhost.example.com", False),
        ("127.0.0.1.example.com", False),
        ("999.1.1.1", False),
        ("[evil]", False),
    ],
)
def test_host_restriction(conf, host, allowed):
    assert any(p.search(host) for p in _host_patterns(conf)) is allowed
    assert re.search(r"if \(\$host_allowed = 0\)\s*\{\s*return 421;", conf)


def _location_blocks(conf: str) -> list[str]:
    """取出每個 location 區塊的內容（以大括號深度比對，忽略引號內的字元）。"""
    masked = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: "_" * len(m[0]), conf)
    blocks = []
    for start in re.finditer(r"\blocation\b[^{};]*\{", masked):
        depth, end = 1, start.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(masked[end], 0)
            end += 1
        blocks.append(conf[start.end() : end - 1])
    return blocks


@pytest.mark.parametrize(
    "header",
    [
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "Referrer-Policy",
        "X-Frame-Options",
    ],
)
def test_security_headers_always(conf, header):
    assert re.search(rf'add_header\s+{header}\s+"[^"]*"\s+always\s*;', conf)


def test_locations_do_not_override_headers(conf):
    """location 內一旦使用 add_header，就不再繼承 server 層的安全標頭。"""
    blocks = _location_blocks(conf)
    assert len(blocks) == len(re.findall(r"^\s*location\b", conf, re.M)) > 0
    assert not any("add_header" in block for block in blocks)

#!/usr/bin/env python3
"""Compare streaming DeepSeek and FPT chat completions on a selected macOS network."""

import argparse
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import re
import socket
import ssl
import statistics
import subprocess
import sys
import time
import unicodedata
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
SYSTEM = "Bạn là trợ lý tiếng Việt. Trả lời trực tiếp, ngắn gọn và đúng định dạng được yêu cầu."
FPT_HOST = "token-api.fpt.ai"
CHAT_PATH = "/v1/chat/completions"
FPT_ASN = "AS18403"
IP_BOUND_IF = 25  # Darwin <netinet/in.h>, IPv4
RATES = {
    "deepseek_off_peak": (0.15, 0.003, 0.60),
    "deepseek_peak": (0.30, 0.006, 1.20),
    "DeepSeek-V4.1-Flash": (0.28, 0.003, 1.20),
    "VN:DeepSeek-V4.1-Flash": (0.14, 0.0015, 0.60),
}
PRICING_SOURCES = {
    "deepseek": "https://api-docs.deepseek.com/quick_start/pricing/",
    "fpt": "https://factory.fpt.ai/pricing",
}


@dataclass(frozen=True)
class Case:
    name: str
    turns: tuple
    expected: object
    json_output: bool = False


CASES = (
    Case("chat_hours", (
        "Tiệm mở cửa 8h–17h từ thứ Hai đến thứ Sáu và đóng Chủ nhật. "
        "Khách hỏi: Chủ nhật tôi mang máy qua sửa được không? Trả lời tối đa hai câu.",
    ), ("chủ nhật", ("đóng cửa", "không"))),
    Case("chat_followup", (
        "Gói giao thường mất 3 ngày, gói giao nhanh mất 1 ngày. Hãy nhớ thông tin này.",
        "Mình đã ghi nhớ hai phương án giao hàng.",
        "Tôi cần nhận hàng vào ngày mai. Gợi ý một gói và cho biết mất bao lâu trong một câu.",
    ), ("giao nhanh", ("1 ngày", "một ngày"))),
    Case("chat_calculation", (
        "Một khách đặt 3 hộp trà, giá 45.000 đồng mỗi hộp, được giảm 15.000 đồng trên tổng đơn. "
        "Hỏi khách phải trả bao nhiêu? Chỉ trả lời số tiền.",
    ), ("120000",)),
    Case("extract_order", (
        'Trích xuất mã và số lượng từ "Cho mình đặt 4 áo mã AB-47, giao chiều thứ Sáu". '
        'Chỉ trả JSON thuần với hai khóa "ma" (chuỗi) và "so_luong" (số nguyên).',
    ), {"ma": "AB-47", "so_luong": 4}, True),
    Case("route_ticket", (
        'Phân loại "Tôi đã chuyển khoản nhưng đơn vẫn báo chưa thanh toán" thành một trong '
        'PAYMENT, DELIVERY, OTHER. Chỉ trả JSON thuần với khóa "category".',
    ), {"category": "PAYMENT"}, True),
    Case("normalize_booking", (
        'Từ "Dời lịch hẹn sang 9 giờ 15 sáng ngày 12 tháng 12 năm 2026", '
        'chỉ trả JSON thuần có "date" theo YYYY-MM-DD và "time" theo HH:MM (24 giờ).',
    ), {"date": "2026-12-12", "time": "09:15"}, True),
)


@dataclass(frozen=True)
class Provider:
    name: str
    host: str
    model: str
    key_name: str
    options: dict = field(default_factory=dict)


class BoundHTTPS(http.client.HTTPSConnection):
    """Use a numeric destination while retaining the original TLS hostname."""

    def __init__(self, host, address, interface_index, tls_context, timeout):
        super().__init__(host, timeout=timeout, context=tls_context)
        self.address = address
        self.interface_index = interface_index
        self.tls_context = tls_context

    def connect(self):
        raw_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            raw_socket.settimeout(self.timeout)
            raw_socket.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, self.interface_index)
            if raw_socket.getsockopt(socket.IPPROTO_IP, IP_BOUND_IF) != self.interface_index:
                raise OSError("macOS did not apply IP_BOUND_IF")
            raw_socket.connect((self.address, self.port))
            self.sock = self.tls_context.wrap_socket(raw_socket, server_hostname=self.host)
        except BaseException:
            raw_socket.close()
            raise


class Network:
    def __init__(self, interface, timeout, network="fpt-vn"):
        if sys.platform != "darwin":
            raise ValueError("This benchmark needs macOS interface binding.")
        if network == "vpn-sg":
            if not re.fullmatch(r"utun\d+", interface):
                raise ValueError("For vpn-sg, choose the macOS VPN interface, e.g. utun4.")
            self.country = "SG"
            self.asn = None
        else:
            if not re.fullmatch(r"en\d+", interface):
                raise ValueError("For fpt-vn, choose a physical macOS network interface, e.g. en1.")
            self.country = "VN"
            self.asn = FPT_ASN
        self.interface = interface
        self.index = socket.if_nametoindex(interface)
        self.timeout = timeout
        self.tls_context = ssl.create_default_context()

    def connect(self, host, address):
        return BoundHTTPS(host, address, self.index, self.tls_context, self.timeout)

    def scoped_route(self, address):
        route = subprocess.run(
            ["/sbin/route", "-n", "get", "-ifscope", self.interface, address],
            capture_output=True, text=True, timeout=5,
        )
        match = re.search(r"^\s*interface:\s*(\S+)$", route.stdout, re.MULTILINE)
        if route.returncode != 0 or not match or match[1] != self.interface:
            raise OSError(f"No route to {address} scoped to {self.interface}")

    def get_json(self, host, address, path, accept="application/json"):
        with closing(self.connect(host, address)) as client:
            client.request("GET", path, headers={"Accept": accept})
            with client.getresponse() as response:
                if response.status != 200:
                    raise OSError(f"{host} returned HTTP {response.status}")
                return json.load(response)

    def resolve(self, host):
        query = urlencode({"name": host, "type": "A"})
        response = self.get_json(
            "cloudflare-dns.com", "1.1.1.1", f"/dns-query?{query}", "application/dns-json",
        )
        addresses = [
            entry["data"] for entry in response.get("Answer", [])
            if entry["type"] == 1 and ipaddress.IPv4Address(entry["data"]).is_global
        ]
        if response.get("Status") != 0 or not addresses:
            raise OSError(f"Bound DNS returned no public IPv4 address for {host}")
        return addresses

    def reachable_address(self, host):
        for address in self.resolve(host):
            try:
                self.scoped_route(address)
                with closing(self.connect(host, address)) as client:
                    client.connect()
                return address
            except OSError:
                continue
        raise OSError(f"No verified TLS route to {host} via {self.interface}")

    def check_egress(self):
        self.scoped_route("1.1.1.1")
        host = "ipinfo.io"
        address = self.reachable_address(host)
        report = self.get_json(host, address, "/json")
        match = re.match(r"AS\d+\b", report.get("org") or "")
        asn = match[0] if match else None
        country = report.get("country")
        if country != self.country or not asn or (self.asn and asn != self.asn):
            expected = f"{self.country} {self.asn}" if self.asn else self.country
            raise OSError(
                f"Expected {expected} via {self.interface}; observed {country or '?'} {asn or '?'}.",
            )
        return {"country": country, "asn": asn, "interface": self.interface}


def load_keys(path, names):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, delimiter, value = line.partition("=")
        if not delimiter or name.strip() not in names:
            continue
        name = name.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        if name in values or not re.fullmatch(r"[\x21-\x7e]+", value):
            raise ValueError(f"{name} needs one nonempty, unambiguous value in {path}")
        values[name] = value
    missing = names - values.keys()
    if missing:
        raise ValueError(f"Missing {', '.join(sorted(missing))} in {path}")
    return values


def sse_events(response):
    data = []
    for raw_line in response:
        line = raw_line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            data.append(line[5:].lstrip(b" "))
        if not line and data:
            yield b"\n".join(data)
            data.clear()
    if data:
        raise ValueError("SSE ended inside an event")


def grade(case, text):
    if case.json_output:
        try:
            result = json.loads(text)
        except ValueError:
            return False
        if not isinstance(result, dict) or result.keys() != case.expected.keys():
            return False
        return all(type(result[key]) is type(value) and result[key] == value
                   for key, value in case.expected.items())

    normalized = unicodedata.normalize("NFC", text).casefold()
    if case.name == "chat_calculation":
        amounts = re.findall(r"\d+(?:[., ]\d{3})*", normalized)
        return ["".join(char for char in amount if char.isdigit()) for amount in amounts] == ["120000"]
    return all(
        any(phrase in normalized for phrase in group)
        if isinstance(group, tuple) else group in normalized
        for group in case.expected
    )


def usage_costs(provider, usage):
    if not isinstance(usage, dict):
        return {}
    prompt = usage.get("prompt_tokens")
    output = usage.get("completion_tokens")
    if type(prompt) is not int or type(output) is not int or min(prompt, output) < 0:
        return {}
    details = usage.get("prompt_tokens_details")
    cached_tokens = details.get("cached_tokens") if isinstance(details, dict) else None
    hit = usage.get("prompt_cache_hit_tokens", cached_tokens)
    if type(hit) is not int or not 0 <= hit <= prompt:
        hit = None
    scenarios = (
        ("deepseek_off_peak", "deepseek_peak")
        if provider.name == "deepseek" else (provider.model,)
    )
    result = {}
    for scenario in scenarios:
        if scenario not in RATES:
            continue
        miss_rate, hit_rate, output_rate = RATES[scenario]

        def cost(cached):
            return (miss_rate * (prompt - cached) + hit_rate * cached + output_rate * output) / 1_000_000

        result[scenario] = {
            "low": cost(prompt if hit is None else hit),
            "high": cost(0 if hit is None else hit),
        }
    return result


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def measure(network, address, provider, key, case, max_tokens, round_number):
    history = [{"role": "system", "content": SYSTEM}]
    history.extend(
        {"role": "assistant" if index % 2 else "user", "content": turn}
        for index, turn in enumerate(case.turns)
    )
    payload = {
        "model": provider.model, "messages": history, "stream": True,
        "stream_options": {"include_usage": True}, "temperature": 0,
        "max_tokens": max_tokens, **provider.options,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "Accept": "text/event-stream", "Connection": "close",
    }
    result = {
        "provider": provider.name, "case": case.name, "round": round_number,
        "requested_model": provider.model, "reported_model": None,
        "system_fingerprint": None, "status": None, "error": None, "started_utc": now_utc(),
        "first_content_ms": None, "last_content_ms": None, "complete_ms": None,
        "finish_reason": None, "done_marker": False, "reasoning_observed": False,
        "usage": None, "accepted": False,
    }
    parts = []
    start = time.perf_counter()

    def elapsed_ms():
        return round((time.perf_counter() - start) * 1000, 3)

    try:
        with closing(network.connect(provider.host, address)) as client:
            client.request("POST", CHAT_PATH, body=body, headers=headers)
            with client.getresponse() as response:
                result["status"] = response.status
                content_type = response.getheader("Content-Type", "").partition(";")[0].lower()
                if response.status != 200:
                    result["error"] = f"http_{response.status}"
                elif content_type != "text/event-stream":
                    result["error"] = "response_is_not_sse"
                else:
                    for event in sse_events(response):
                        if event == b"[DONE]":
                            result["done_marker"] = True
                            break
                        chunk = json.loads(event)
                        if not isinstance(chunk, dict) or chunk.get("error"):
                            result["error"] = "provider_sse_error"
                            break
                        result["reported_model"] = chunk.get("model") or result["reported_model"]
                        result["system_fingerprint"] = chunk.get("system_fingerprint") or result["system_fingerprint"]
                        result["usage"] = chunk.get("usage") or result["usage"]
                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}
                            result["reasoning_observed"] |= bool(delta.get("reasoning_content"))
                            content = delta.get("content")
                            if isinstance(content, str) and content:
                                stamp = elapsed_ms()
                                if result["first_content_ms"] is None and content.strip():
                                    result["first_content_ms"] = stamp
                                result["last_content_ms"] = stamp
                                parts.append(content)
                            result["finish_reason"] = choice.get("finish_reason") or result["finish_reason"]
    except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError) as error:
        result["error"] = type(error).__name__

    result["complete_ms"] = elapsed_ms()
    result["answer"] = "".join(parts)
    if result["error"] is None:
        if result["first_content_ms"] is None or result["finish_reason"] is None:
            result["error"] = "incomplete_or_empty_stream"
        else:
            result["accepted"] = result["finish_reason"] == "stop" and grade(case, result["answer"])
    result["estimated_usd"] = usage_costs(provider, result["usage"])
    return result


def timing_stats(values):
    if not values:
        return None
    values.sort()
    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": values[math.ceil(0.95 * len(values)) - 1],
    }


def summarize(provider, rows):
    ok = [row for row in rows if row["error"] is None]
    accepted = sum(row["accepted"] for row in rows)
    scenarios = set().union(*(row["estimated_usd"] for row in rows))
    cost_per_accepted = {}
    for scenario in sorted(scenarios):
        costs = [row["estimated_usd"][scenario] for row in rows if scenario in row["estimated_usd"]]
        complete_coverage = len(costs) == len(rows)
        cost_per_accepted[scenario] = {
            "priced_attempts": len(costs),
            "usd_per_accepted": {
                bound: sum(cost[bound] for cost in costs) / accepted for bound in ("low", "high")
            } if accepted and complete_coverage else None,
        }

    return {
        "provider": provider.name, "attempted": len(rows), "errors": len(rows) - len(ok),
        "error_rate": (len(rows) - len(ok)) / len(rows) if rows else None,
        "accepted": accepted, "acceptance_rate": accepted / len(rows) if rows else None,
        "reasoning_observed": sum(row["reasoning_observed"] for row in rows),
        "first_content": timing_stats([row["first_content_ms"] for row in ok]),
        "last_content": timing_stats([row["last_content_ms"] for row in ok]),
        "complete": timing_stats([row["complete_ms"] for row in ok]),
        "cost_per_accepted": cost_per_accepted,
    }


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-route", action="store_true", help="Check DNS/TLS/egress without tokens (default).")
    mode.add_argument("--run", action="store_true", help="Send billable inference requests.")
    parser.add_argument("--network", choices=("fpt-vn", "vpn-sg"), default="fpt-vn",
                        help="Expected egress network (default: fpt-vn).")
    parser.add_argument("--interface", required=True, help="macOS interface for the selected network.")
    parser.add_argument("--fpt-model", choices=("DeepSeek-V4.1-Flash", "VN:DeepSeek-V4.1-Flash"),
                        default="VN:DeepSeek-V4.1-Flash")
    parser.add_argument("--deepseek-effort", choices=("none", "low", "high", "max"))
    parser.add_argument("--fpt-options", type=json.loads, default={},
                        help="Optional JSON object with thinking, reasoning_effort, chat_template_kwargs or stream_options.")
    parser.add_argument("--rounds", type=int, default=4, help="Repeats of all six cases per provider (default: 4).")
    parser.add_argument("--max-tokens", type=int, default=128, help="Completion cap per request (default: 128).")
    parser.add_argument("--timeout", type=float, default=20, help="Connect/read inactivity timeout in seconds.")
    parser.add_argument("--seed", type=int, default=17, help="Reproducible prompt order (default: 17).")
    parser.add_argument("--env", type=Path, help="Private credentials file outside this checkout.")
    parser.add_argument("--out", type=Path, help="New private JSONL outside this checkout.")
    args = parser.parse_args()
    if args.run and (not args.env or not args.out):
        parser.error("--run requires explicit --env and --out paths outside this checkout")
    if args.run and any(HERE.parent in path.resolve().parents for path in (args.env, args.out)):
        parser.error("Keep credentials and raw logs outside the repository.")
    if args.rounds < 1 or not 1 <= args.max_tokens <= 4096 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("Use positive rounds/timeout and max-tokens from 1 to 4096.")
    allowed_options = {"thinking", "reasoning_effort", "chat_template_kwargs", "stream_options"}
    if not isinstance(args.fpt_options, dict) or args.fpt_options.keys() - allowed_options:
        parser.error("--fpt-options must be a JSON object with only the documented CLI option keys.")
    return args


def run(args):
    deepseek_options = {} if args.deepseek_effort is None else {"reasoning_effort": args.deepseek_effort}
    providers = (
        Provider("deepseek", "api.deepseek.com", "deepseek-flash", "DEEPSEEK_API_KEY", deepseek_options),
        Provider("fpt", FPT_HOST, args.fpt_model, "FPT_API_KEY", args.fpt_options),
    )
    network = Network(args.interface, args.timeout, args.network)
    egress = network.check_egress()
    print(f"Egress: {egress['interface']} → {egress['country']} / {egress['asn']}", flush=True)
    addresses = {provider.host: network.reachable_address(provider.host) for provider in providers}
    for host in addresses:
        print(f"Verified interface-scoped TLS to {host}:443", flush=True)
    if not args.run:
        return 0

    keys = load_keys(args.env, {provider.key_name for provider in providers})
    output = args.out
    rows = {provider.name: [] for provider in providers}
    rng = random.Random(args.seed)

    with open(output, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as log:
        def record(kind, data):
            print(json.dumps({"event": kind, **data}, ensure_ascii=False), file=log, flush=True)

        record("metadata", {
            "started_utc": now_utc(), "network": args.network, "egress": egress, "target_ips": addresses,
            "providers": [{
                "name": provider.name, "url": f"https://{provider.host}{CHAT_PATH}",
                "model": provider.model, "options": provider.options,
            } for provider in providers],
            "rounds": args.rounds, "max_tokens": args.max_tokens, "timeout_s": args.timeout,
            "seed": args.seed, "connection": "fresh IPv4 TCP/TLS per request; DNS resolved before timing",
            "system_prompt": SYSTEM, "cases": [{"id": case.name, "turns": case.turns,
                                                "checks": case.expected} for case in CASES],
            "pricing_snapshot_as_of": "2026-12-09", "pricing_sources": PRICING_SOURCES,
            "usd_per_million": {"order": ["uncached_input", "cached_input", "output"], "rates": RATES},
        })
        print(f"Writing {2 * len(CASES) * args.rounds} planned calls to {output}", flush=True)
        pair_number = 0
        stop_reason = None
        try:
            for round_number in range(1, args.rounds + 1):
                cases = list(CASES)
                rng.shuffle(cases)
                for case in cases:
                    for provider in providers[::(-1 if pair_number % 2 else 1)]:
                        row = measure(network, addresses[provider.host], provider,
                                      keys[provider.key_name], case, args.max_tokens, round_number)
                        rows[provider.name].append(row)
                        record("attempt", row)
                        outcome = row["error"] or ("accepted" if row["accepted"] else "failed_check")
                        print(f"{round_number:2} {case.name:<19} {provider.name:<8} "
                              f"{outcome:<24} first={row['first_content_ms']} ms "
                              f"total={row['complete_ms']} ms", flush=True)
                        if row["status"] in {401, 402, 403, 404}:
                            raise RuntimeError(f"{provider.name}: {outcome}")
                    pair_number += 1
        except (KeyboardInterrupt, RuntimeError) as error:
            stop_reason = str(error) or "interrupted"
            print(f"Stopped early: {stop_reason}", file=sys.stderr)

        try:
            if network.check_egress() != egress:
                raise OSError("Egress network changed since the start of the benchmark.")
            egress_rechecked = True
        except (OSError, ValueError, http.client.HTTPException, subprocess.TimeoutExpired) as error:
            egress_rechecked = False
            print(f"Final egress check failed: {error}", file=sys.stderr)

        summary = {
            "finished_utc": now_utc(), "stop_reason": stop_reason, "egress_rechecked": egress_rechecked,
            "providers": [summarize(provider, rows[provider.name]) for provider in providers],
        }
        record("summary", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if stop_reason or not egress_rechecked else 0


if __name__ == "__main__":
    try:
        sys.exit(run(parse_args()))
    except (OSError, ValueError, http.client.HTTPException, subprocess.TimeoutExpired) as error:
        sys.exit(f"Benchmark did not start: {error}")

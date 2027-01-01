"""Generate Surge subscriptions from public sources. SPDX-License-Identifier: AGPL-3.0-only"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fnmatch
import ipaddress
import json
import os
import re
import subprocess

ROOT = Path("rules")
BASE = "https://ruleset.skk.moe/List/"
PROXY = "https://raw.githubusercontent.com/Loyalsoldier/surge-rules/release/proxy.txt"
# Each input is checked separately so a large input cannot hide another's failure.
SOURCES = {
    "SpeedTest": {"domainset/speedtest": 2000},
    "AI": {"non_ip/ai": 35, "non_ip/apple_intelligence": 4, "ip/ai": 400},
    "Stream": {"non_ip/stream": 220, "ip/stream": 10},
    "Direct": {"non_ip/domestic": 600, "ip/china_ip": 2500},
    "Apple": {"non_ip/apple_services": 15, "ip/apple_services": 6},
    "Microsoft": {"non_ip/microsoft": 50},
    "Proxy": {"proxy": 16000},
}
DOMAIN_SETS = {"Proxy", "SpeedTest"}
VIDEO = ("cache.video.iqiyi.com", "apm-misaka.biliapi.net")
ADD = {
    "AI": ["DOMAIN-SUFFIX,oaiusercontent.com", "DOMAIN-SUFFIX,copilot.microsoft.com",
           "DOMAIN-SUFFIX,copilot.com", "DOMAIN-SUFFIX,claudeusercontent.com"],
    "Stream": ["DOMAIN-SUFFIX,ytimg.com", "DOMAIN-SUFFIX,youtu.be", "DOMAIN,yt3.ggpht.com"],
    "Direct": ["DOMAIN-SUFFIX,cn", "DOMAIN,res.public.onecdn.static.microsoft"] + ["DOMAIN," + h for h in VIDEO],
    "Proxy": ["api.github.com"],
}
DROP = {
    "AI": {"DOMAIN,api.github.com"},
    "Stream": {"DOMAIN," + h for h in VIDEO},
}
HOST = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
GEMINI_URL = r"URL-REGEX,https://www\.google\.com/.*continue=https://gemini\.google\.com.+"

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def address(key):
    return PROXY if key == "proxy" else BASE + key + ".conf"

def normalize(key, line):
    require(len(line) < 1024 and line.isascii() and line.isprintable(), key + ": invalid text")
    if key in ("proxy", "domainset/speedtest"):
        host = line.removeprefix(".")
        # LoyalSoldier also publishes brand TLDs such as .google and .apple.
        tld = (key == "proxy" and line.startswith(".") and "." not in host
               and re.fullmatch(r"[a-z][a-z0-9-]{2,62}", host)
               and host not in {"com", "net", "org", "gov", "edu", "int", "local", "lan"})
        require(HOST.fullmatch(host) and ("." in host or tld), key + ": invalid domain")
        return line.lower()
    parts = line.split(",")
    kind = parts[0]
    if kind in ("IP-CIDR", "IP-CIDR6", "IP-ASN"):
        require(len(parts) == 2 or (len(parts) == 3 and parts[2] == "no-resolve"), key + ": IP flags")
        if kind == "IP-ASN":
            require(parts[1].isdigit() and 0 < int(parts[1]) < 2**32, key + ": ASN")
        else:
            net = ipaddress.ip_network(parts[1])
            require(net.version == (4 if kind == "IP-CIDR" else 6)
                    and net.prefixlen >= 8 and net.is_global, key + ": unsafe prefix")
        return kind + "," + parts[1] + ",no-resolve"
    require(not key.startswith("ip/"), key + ": expected IP entries")
    if line == GEMINI_URL and key == "non_ip/ai":
        return line
    require(len(parts) == 2, key + ": invalid fields")
    value = parts[1]
    if kind in ("DOMAIN", "DOMAIN-SUFFIX"):
        require(HOST.fullmatch(value) and "." in value, key + ": bad host")
    elif kind == "DOMAIN-KEYWORD":
        require(re.fullmatch(r"[a-zA-Z0-9_.-]{3,}", value), key + ": bad keyword")
    elif kind == "DOMAIN-WILDCARD":
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+\?[a-zA-Z0-9_.-]+", value), key + ": wildcard")
    elif kind in ("PROCESS-NAME", "USER-AGENT"):
        require(re.fullmatch(r"[a-zA-Z0-9_ .%*+-]+", value) and len(value.strip("*")) >= 2,
                key + ": invalid process or agent")
    else:
        raise ValueError(key + ": unexpected rule type")
    return line

def fetch(item):
    key, minimum = item
    data = subprocess.check_output([
        "curl", "-q", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "3",
        "--retry", "3", "--retry-all-errors", "--max-time", "35",
        "--max-filesize", "5000000", address(key)
    ]).decode("utf-8-sig")
    rows = [normalize(key, x.strip()) for x in data.splitlines()
            if x.strip() and not x.lstrip().startswith(("#", ";", "//"))]
    require(len(set(rows)) >= minimum, key + ": too few distinct rules")
    if key != "proxy":
        declared = re.search(r"(?m)^# Size:\s*(\d+)", data)
        require(declared and len(rows) == int(declared[1]), key + ": incomplete source")
    return key, rows

def combine(name, inputs):
    lines = list(ADD.get(name, ()))
    for key in SOURCES[name]:
        for row in inputs[key]:
            if row in DROP.get(name, ()):
                continue
            lines.append(row)
    if name in DOMAIN_SETS:
        unique = set(lines)
        return sorted(x for x in unique if x.startswith(".") or
                      not any("." + ".".join(x.split(".")[i:]) in unique
                              for i in range(x.count(".")+1)))
    return list(dict.fromkeys(lines))

def match(name, lines, host):
    for row in lines:
        if name in DOMAIN_SETS:
            if row == host or (row.startswith(".") and (host == row[1:] or host.endswith(row))):
                return True
            continue
        t, _, v = row.partition(",")
        if t == "DOMAIN" and host == v:
            return True
        if t == "DOMAIN-SUFFIX" and (host == v or host.endswith("." + v)):
            return True
        if t == "DOMAIN-KEYWORD" and v in host:
            return True
        if t == "DOMAIN-WILDCARD" and fnmatch.fnmatchcase(host, v):
            return True
    return False

def validate(groups):
    expected = {
        "SpeedTest": "fast.com www.speedtest.net speed.cloudflare.com",
        "AI": "chatgpt.com files.oaiusercontent.com claude.ai api.anthropic.com "
              "copilot.microsoft.com copilot.com www.copilot.com apple-relay.apple.com gemini.google.com",
        "Stream": "www.netflix.com video.nflxvideo.net www.youtube.com i.ytimg.com "
                  "r1.googlevideo.com www.disneyplus.com intl.iqiyi.com linear.tv.apple.com",
        "Direct": "www.baidu.com example.cn cache.video.iqiyi.com apm-misaka.biliapi.net "
                  "swcdn.apple.com officecdn.microsoft.com download.windowsupdate.com "
                  "officecdnmac.microsoft.com res.public.onecdn.static.microsoft www.icloud.com.cn",
        "Apple": "www.apple.com icloud.com account.apple.com idmsa.apple.com",
        "Microsoft": "www.bing.com login.live.com office.com account.microsoft.com "
                     "login.microsoftonline.com www.microsoft.com www.office.com m365.cloud.microsoft "
                     "teams.microsoft.com outlook.office.com onedrive.live.com",
        "Proxy": "www.google.com github.com api.github.com raw.githubusercontent.com "
                 "x.com docker.io telegram.org t.me",
    }
    for name, hosts in expected.items():
        for h in hosts.split():
            first = next((n for n, ls in groups.items() if match(n, ls, h)), None)
            require(first == name, f"{h}: expected {name}, got {first}")
    print(sum(len(x.split()) for x in expected.values()), "domain routing checks passed")

def encode(name, lines):
    kind = "DOMAIN-SET" if name in DOMAIN_SETS else "RULE-SET"
    header = [f"# {name} / {kind} / {len(lines)}",
              "# Generated by https://github.com/ArronYin/surge-rules (merged and filtered)"]
    if name == "Proxy":
        header.append("# Loyalsoldier/surge-rules / GPL-3.0 / see LICENSES/GPL-3.0.txt")
    else:
        header.append("# SukkaW/Surge / AGPL-3.0 / see LICENSES/AGPL-3.0.txt")
    if name == "Direct":
        header.extend(["# China IPv4 data by Sukka and chnroutes2 / CC BY-SA 2.0",
                       "# https://creativecommons.org/licenses/by-sa/2.0/ (added no-resolve)"])
    header.extend("# Source: " + address(k) for k in SOURCES[name])
    return "\n".join(header + lines) + "\n"

def main():
    sources = [item for mapping in SOURCES.values() for item in mapping.items()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        inputs = dict(pool.map(fetch, sources))
    sizes = {k: len(v) for k,v in inputs.items()}
    meta = ROOT / "counts.json"
    if meta.exists():
        for k, old in json.loads(meta.read_text()).items():
            if k in sizes:
                require(old*0.75 <= sizes[k] <= old*1.50, k + ": unexpected size change")
    groups = {k: combine(k, inputs) for k in SOURCES}
    validate(groups)
    ROOT.mkdir(exist_ok=True)
    for name, rows in groups.items():
        (ROOT / (name + ".list")).write_text(encode(name, rows), encoding="utf-8")
        print(name, len(rows))
    meta.write_text(json.dumps(sizes, indent=2, sort_keys=True) + "\n")
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("## Surge rules\n\n|Group|Rules|\n|---|---:|\n")
            for name, rows in groups.items():
                f.write(f"|{name}|{len(rows)}|\n")

if __name__ == "__main__":
    main()

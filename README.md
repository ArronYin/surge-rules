# Surge 分流订阅

[![Update Surge rules](https://github.com/ArronYin/surge-rules/actions/workflows/update.yml/badge.svg)](https://github.com/ArronYin/surge-rules/actions/workflows/update.yml)

每组一个地址。GitHub Actions 负责抓取、整理和发布，客户端只需订阅生成的文件。

## 使用

复制 [Surge.txt 的七行规则](https://raw.githubusercontent.com/ArronYin/surge-rules/main/Surge.txt) 到现有 `[Rule]`，按需改成自己的策略名。保留本地优先规则，把这七行放在它们之后、地区判断和 FINAL 之前。不要把整个 Surge.txt 当作一个 RULE-SET 订阅。

```ini
DOMAIN-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/SpeedTest.list,SpeedTest,extended-matching,update-interval=21600
RULE-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/AI.list,AI,no-resolve,extended-matching,update-interval=21600
RULE-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/Stream.list,Stream,no-resolve,extended-matching,update-interval=21600
RULE-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/Direct.list,"🌐 Direct",no-resolve,extended-matching,update-interval=21600
RULE-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/Apple.list,Apple,no-resolve,extended-matching,update-interval=21600
RULE-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/Microsoft.list,Microsoft,no-resolve,extended-matching,update-interval=21600
DOMAIN-SET,https://raw.githubusercontent.com/ArronYin/surge-rules/main/rules/Proxy.list,"🔰 Proxy",extended-matching,update-interval=21600
```

Surge 按顺序匹配，先命中的规则生效。组内去重，跨组保留部分有意的覆盖关系。

| 顺序 | 策略 | 分流范围 |
| --- | --- | --- |
| 1 | [SpeedTest](rules/SpeedTest.list) | 测速优先，包括 fast.com |
| 2 | [AI](rules/AI.list) | AI 服务、Apple Intelligence、Copilot（包括 copilot.microsoft.com 和跳转后的 copilot.com）及相关地址，优先于 Apple 和 Microsoft |
| 3 | [Stream](rules/Stream.list) | 海外流媒体，含 YouTube 和 Netflix |
| 4 | [🌐 Direct](rules/Direct.list) | .cn、国内服务、国内下载和中国大陆 IPv4 段。包含两个从 Stream 移出的国内视频主机。res.public.onecdn.static.microsoft 整个主机固定走此策略 |
| 5 | [Apple](rules/Apple.list) | 其余 Apple 服务和 IP |
| 6 | [Microsoft](rules/Microsoft.list) | 微软官网、登录、Office 和其余 Microsoft 服务，含 www.microsoft.com 及 login.microsoftonline.com |
| 7 | [🔰 Proxy](rules/Proxy.list) | 通用海外域名，含 api.github.com、telegram.org 和 t.me |

七行中的 IP 规则使用 `no-resolve`，仅匹配 IP 请求或已有解析结果，不提前触发 DNS。需要按解析结果直连国内地址时，在后面保留 `GEOIP,CN,"🌐 Direct"`。如需对内网地址做二次判断，可在七行后先放允许 DNS 查询的内网 IP 规则，再放 GEOIP 和 FINAL。详见 [Surge 规则集](https://manual.nssurge.com/rules/ruleset.html) 和 [域名规则](https://manual.nssurge.com/rules/domain.html)。

## 更新和检查

- [工作流](.github/workflows/update.yml) 按北京时间每天 01:23、07:23、13:23、19:23 计划运行。可在 [Actions](https://github.com/ArronYin/surge-rules/actions/workflows/update.yml) 选择 **Run workflow** 手动刷新 main。计划任务可能延迟。客户端按自身的 21600 秒间隔拉取。
- [build.py](build.py) 从 12 个公开来源读取规则，校验格式、条数下限、Sukka 声明的数量和相对[上次输入规模](rules/counts.json)的变化。超出上次的 75% 到 150% 或域名分流检查失败时，终止本次生成，保留已发布版本。
- 域名测试检查示例主机在七组中的首个命中结果，不覆盖真实客户端的进程、网络、DNS、SNI 或出口连通性。
- 仅在输出或统计变化时提交。发布后核对固定版本和 main 分支的公开下载内容。main 暂时有缓存差异时会给出警告。

## 来源与许可

各文件头列出了对应上游地址。生成器对输入做格式转换、合并、去重和例外调整。

- [SukkaW/Surge](https://github.com/SukkaW/Surge) 提供测速、AI、流媒体、国内、Apple 和 Microsoft 规则，见 [AGPL-3.0](LICENSES/AGPL-3.0.txt)。[中国大陆 IPv4 数据](https://ruleset.skk.moe/List/ip/china_ip.conf) 来自 Sukka 和 [chnroutes2](https://github.com/misakaio/chnroutes2)，沿用 [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)，加上了 no-resolve。
- [Loyalsoldier/surge-rules](https://github.com/Loyalsoldier/surge-rules) 提供 [proxy.txt](https://raw.githubusercontent.com/Loyalsoldier/surge-rules/release/proxy.txt)，见 [GPL-3.0](LICENSES/GPL-3.0.txt)。

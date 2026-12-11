# uuremote-py

把「UU远程」逆向成 Python 库 + HTTP API。

和 Node 版本最大的不同：**QUIC 传输在这里是真能跑的**。`aioquic` 支持自定义 ALPN，
所以 `x-uuremote-quic` 的握手、TLS 1.3、双向流都能实际完成，而不是只能标记为 blocked。

> 现状：控制面（账号/设备/会话/事件）+ QUIC 传输已实现并测试通过；
> 厂商在 QUIC 之上的应用层分帧、媒体承载、采集编码仍未还原。

---

## 1. 功能矩阵

| # | 功能 | 状态 | 依据 |
|---|---|---|---|
| 1 | 票据登录 `login/by_ticket` | ✅ | Web 前端 bundle |
| 2 | 用户信息 / 扫码 / 消息中心 | ✅ | `/api/v1/web/*` |
| 3 | 设备列表、局域网发现 | ✅ | `/api/v1/web/device/*` |
| 4 | 设备 RPC（关机/重启进 BIOS/唤醒检查） | ✅ | `/api/v1/web/rpc/{id}/request` |
| 5 | 会话生命周期（建房/进房/离开） | ✅ | 信令事件名 |
| 6 | 信令事件推送 | ✅ | `X-NRD-*` 头 + Socket.IO |
| 7 | **QUIC 传输（ALPN `x-uuremote-quic`）** | ✅ | aioquic 实测握手成功 |
| 8 | RTP 头编解码 | ✅ | RTP 扩展 URI |
| 9 | RTCP TWCC 反馈解析 | ✅ | `transport-wide-cc-02` |
| 10 | SDP 传输属性注入/探测 | ✅ | SDP 属性字面量 |
| 11 | 信令字段级 schema | ⚠️ 未证实 | 事件名已知，字段未知 |
| 12 | QUIC 之上的应用层分帧 | ⚠️ 未证实 | 需动态抓包 + 反编译 |
| 13 | SRTP 媒体承载 | ❌ 未实现 | — |
| 14 | 屏幕采集 / 硬件编码 | ❌ 未实现 | 需 DXGI/NVENC |
| 15 | 输入注入 / 虚拟显示器 | ❌ 未实现 | 需原生驱动 |

---

## 2. 为什么 Python 能跑 QUIC

客户端用的是 **ngtcp2 1.10.0 + quictls**，ALPN `x-uuremote-quic`（静态分析证实）。

- Node：`node:quic` 不存在；`@matrixai/quic` 要求调用方实现 TLS `ClientCryptoOps` → 做不到。
- Python：`aioquic` 是完整的纯 Python QUIC/TLS 1.3 实现，`QuicConfiguration(is_client=True, alpn_protocols=[...])` 直接支持。

实测（`GET /v1/quic/selftest`，起本地回环服务再连）：

```json
{"echo": "ping", "alpn": "x-uuremote-quic", "port": 51174}
```

`alpn` 是握手后从 TLS 会话里读出来的，不是我们自己填的常量。

---

## 3. 安装与运行

```bash
cd uuremote-py
python -m pip install -e .

# 可选：上游凭据
set UU_TOKEN=...                 # 来自 login/by_ticket
set UU_SIGNAL_URL=wss://<host>/socket.io/

python -m uuremote               # 或 uu-api
```

默认 `http://127.0.0.1:8848`，自带 OpenAPI 文档：`/docs`、`/openapi.json`。

| 环境变量 | 说明 | 默认 |
|---|---|---|
| `UU_HOST` / `UU_PORT` | 监听地址 | `127.0.0.1:8848` |
| `UU_API_KEY` | 设置后 `/v1/*` 需 `Authorization: Bearer <key>` | 空 |
| `UU_WEB_BASE` | 上游 Web API | `https://uuyc.webapp.163.com` |
| `UU_TOKEN` | 会话 token | 空 |
| `UU_SIGNAL_URL` | Socket.IO 地址 | 空 |
| `UU_USER_ID` | `X-Param-user-id` | 空 |
| `UU_AUTH_HEADER` / `UU_AUTH_SCHEME` | 上游鉴权头形式 | `Authorization` / `Bearer` |

---

## 4. API

```bash
curl http://127.0.0.1:8848/v1/health
curl http://127.0.0.1:8848/v1/capabilities      # 逐项 implemented/unverified/blocked
curl http://127.0.0.1:8848/v1/constants

curl -X POST http://127.0.0.1:8848/v1/auth/ticket -H 'content-type: application/json' -d @ticket.json
curl http://127.0.0.1:8848/v1/me

curl http://127.0.0.1:8848/v1/devices
curl "http://127.0.0.1:8848/v1/devices/<id>/lan?ignore_router=true"
curl -X POST http://127.0.0.1:8848/v1/devices/<id>/rpc -H 'content-type: application/json' -d '{"p":"shutdown"}'
curl -X POST http://127.0.0.1:8848/v1/devices/<id>/reboot-bios

curl -X POST http://127.0.0.1:8848/v1/sessions -H 'content-type: application/json' -d '{"role":"controlled"}'
curl http://127.0.0.1:8848/v1/sessions
curl -X DELETE http://127.0.0.1:8848/v1/sessions/<id>

curl http://127.0.0.1:8848/v1/quic/selftest     # 本地 QUIC 回环，验证 ALPN
ws://127.0.0.1:8848/v1/events                   # 信令/会话事件推送
```

`p` 的合法值：`check_router_wol` / `shutdown` / `reboot_bios`。

---

## 5. 作为库使用

```python
import asyncio
from uuremote.transport.quic import quic_connect, serve_echo, selftest
from uuremote.sessions import SessionManager
from uuremote.config import Config

async def main():
    print(await selftest())                      # {'echo': 'ping', 'alpn': 'x-uuremote-quic', ...}

    async with serve_echo() as (_, port):
        async with quic_connect("127.0.0.1", port, verify=False) as client:
            print(client.alpn, await client.request(b"hello"))

    manager = SessionManager(signal_url="wss://...", token="...")
    record = await manager.create(role="controlled")
    print(record.to_dict())

asyncio.run(main())
```

---

## 6. 测试

```bash
python -m pytest -q
```

```
12 passed
```

覆盖：RTP 头往返/扩展/异常、TWCC 状态解码与丢包率、SDP 注入与幂等、
HTTP 路由与能力报告、**QUIC ALPN 协商与流读写（真实握手）**。

---

## 7. 目录

```
uuremote/
├── constants.py        协议常量（ALPN、头名、事件名、API 路径、RPC 操作）
├── config.py           配置与校验
├── upstream.py         上游 REST（httpx，超时/错误归一）
├── signal.py           Socket.IO 客户端（X-NRD-* 头）
├── sessions.py         会话状态机
├── api.py              FastAPI 路由 + WebSocket 事件
├── features/
│   ├── auth.py         账号
│   └── devices.py      设备与设备控制
├── media/
│   ├── rtp.py          RTP 头
│   ├── rtcp.py         TWCC 反馈
│   └── sdp.py          SDP 传输属性
└── transport/
    └── quic.py         aioquic 客户端/回环服务端 + selftest
```

---

## 8. 三个版本的分工

| 版本 | 定位 | QUIC |
|---|---|---|
| `uuremote-py`（本目录） | 控制面 API + 协议原语 + QUIC 传输验证 | ✅ 可用 |
| `uuremote-rs` | 性能侧 sidecar（quinn），媒体面首选 | ✅ 可用 |
| `uuremote-node` | 纯 JS 网关（无原生依赖） | ⛔ 不可用 |

Python 版本适合做「协议实验室 + 控制面服务」：改起来快、能跑 QUIC、能直接出 OpenAPI。

---

## 9. 合规边界

- 仅做协议互操作；不含绕过账号鉴权、伪造客户端身份证明、规避风控的实现。
- 连接官方服务需使用**你自己的账号**，并自行承担目标产品用户协议与当地法律风险。
- 开源发布建议以「协议文档 + 自建服务端」为主，避免分发可直连官方账号的整包客户端。

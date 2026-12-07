# 07 · rag-eval-lite 召回测试 + Langfuse 调用链跟踪实战

> **本篇定位**：两个工具各管一件事——
> **rag-eval-lite** 回答"检索得准不准"（离线、可量化、进 CI）；
> **Langfuse v4** 回答"哪一步慢了 / 哪一步丢了数据"（在线、可视化、反哺测试集）。
> **版本基线**：生产 = Dify 1.5.0（内置 `langfuse~=2.51.3`，走旧版 REST ingestion）｜ Langfuse v4（自托管，必须 `dual` 模式）

## 1. 总体分工

```text
电力政策题库 JSONL ──▶ rag-eval-lite 离线打分 ──▶ recall@k / mrr / ndcg 等指标门禁
                                              │
用户真实提问 ──▶ Dify 1.5.0 Chatflow ──▶ Celery 异步上报 ──▶ Langfuse v4 ──▶ Trace / Retriever / Token
                                              │
                                  线上 bad case 导出 ──▶ 回流进测试集（闭环）
```

日常调分段/检索策略 → rag-eval-lite 给数字；线上出问题 → Langfuse 定位到具体节点，再把 bad case 变成测试集新 case。

---

## 2. rag-eval-lite 如何实现召回测试

**原理**：纯 Python、零第三方依赖、不调模型。把"问题 + 期望条款 ID"写成 JSONL 测试集，与召回结果（run.jsonl 或直接接检索函数）比对，输出经典 IR 指标。`relevant_ids` 就是按条切块时的条款 ID，与项目"分块按条 + 元数据 16 项"设计天然对齐。

**安装坑**：PyPI 上 `rag-eval-lite` 是同名不同项目，必须从 GitHub 装：

```bash
pip install git+https://github.com/narayana006/rag-eval-lite   # Python ≥ 3.10
```

**数据集格式**（`qa.jsonl`，一行一个）：

```json
{"id":"q01","question":"分布式光伏 2025 年上网电价如何确定？","relevant_ids":["发改价格〔2025〕xx号#3"],"expected_answer":"按当地燃煤基准价+市场化交易形成","must_contain":["燃煤基准价"]}
{"id":"q02","question":"电力辅助服务补偿费用由谁承担？","relevant_ids":["国能发监管〔2024〕xx号#7"],"expected_answer":"由发电侧与用户侧按规则分摊"}
```

**三种接法**：

```bash
# 1) 自带 BM25 基线跑自建语料
rag-eval-lite score --dataset qa.jsonl --corpus ./policy_chunks -k 5

# 2) 接自己的检索函数（Flask 封装的 Dify API / ClickHouse 直查）
rag-eval-lite score --dataset qa.jsonl --retriever my_retriever:search -k 5

# 3) 非 Python 链路：先录制 run.jsonl 再离线打分（CI 友好）
rag-eval-lite score --dataset qa.jsonl --run run.jsonl -k 5
```

## 3. rag-eval-lite 的指标

| 类别 | 指标 | 含义 |
|---|---|---|
| 召回类 | `recall@k` | 前 k 条命中标准答案的比例 |
| | `precision@k` | 前 k 条中相关结果占比 |
| | `hit@k` | 前 k 条是否命中 |
| 排序类 | `mrr` | 第一个相关结果排第几（倒数排名） |
| | `ndcg@k` | 分级相关性排序质量 |
| 答案类 | `exact_match` / `contains` / `token_f1` / `groundedness` | 答案侧确定性校验 |

输出支持结构化 JSON 与单文件 HTML 报告，直接进 CI 做阈值门禁。**阈值建议**：`recall@5 ≥ 0.85`、`mrr ≥ 0.8`（电力政策宁可少答不可错答，阈值宁高勿低）。

> 提醒：该包是 0.1.0 早期版本，模型型 faithfulness/relevance 没有内置（只留 Judge 接口），别当 RAGAS 用。

## 4. Langfuse v4 如何实现调用链跟踪

**链路**：Dify 1.5.0 内置 `langfuse~=2.51.3` SDK → 应用级 Tracing 开关 → Celery 异步上报 → Langfuse v4（ClickHouse 存储）→ Trace / Retriever / Token。

**关键配置**：
- **写入模式必须 `dual`**：v4 默认 `events_only` 会直接丢弃旧版 `/api/public/ingestion` 数据（Celery 还照打 success），Langfuse 部署目录 `.env` 的 web 和 worker 两边都要加 `LANGFUSE_MIGRATION_V4_WRITE_MODE=dual`。
- **应用级配置，不是全局**：Dify 侧在应用的 Monitoring → Tracing app performance 里填 Secret Key / Public Key / Host，`.env` 全局变量不生效。
- **Host 填宿主机内网 IP**（如 `http://192.168.x.x:3000`），别写 `localhost`/`127.0.0.1`（容器内 localhost 是容器自己），别写 cloud.langfuse.com（私有化数据不出内网）。

## 5. Langfuse 的观测项（验收清单）

| 观测项 | 期望 | 说明 |
|---|---|---|
| **Trace** | `name=message` 记录，可点进去 | 整条调用链 |
| **Prompt** | Generation Input 里有用户问题 | 新 Agent 应用默认关闭"采集内容"，需开启 |
| **Token** | `promptTokens` / `completionTokens` / `totalTokens` | 缺 id 的 Generation 会被 v4 跳过，需打 UUID 补丁 |
| **Retriever** | `dataset_retrieval` 记录，含 `documents` 和耗时 | 1.4.1 有节点级 trace 丢失 bug，1.5.0 已修 |

## 6. 排错速查

| 症状 | 根因 | 处理 |
|---|---|---|
| 配置成功但 Langfuse 一条都没有 | v4 `events_only` 丢弃旧 ingestion | 改 `dual`，web + worker 都改并重起 |
| Trace 有、Generation 没有 | observation 缺 `id` 被 v4 跳过 | 打 UUID 补丁（site-packages，重建容器后需重打） |
| 看不到用户问题原文 | 新版 Agent 默认关闭采集内容 | 打开采集内容开关 |

## 7. 闭环：把 Langfuse Trace 变成回归测试集

1. 捞 bad case：Langfuse 按低分/反馈筛出回答不准的 Trace，导出 `input` 与 `dataset_retrieval.documents`。
2. 转测试 case：写入 `qa.jsonl`，`relevant_ids` 人工核对正确条款 ID。
3. 进 CI 门禁：跑 `rag-eval-lite score --dataset qa.jsonl --run run.jsonl -k 5`，阈值 `recall@5 ≥ 0.85`、`mrr ≥ 0.8`。
4. 验证修复：重跑线上同一问题，看 Retriever 节点是否召回正确条款、耗时有无劣化。

---

### 参考来源（核实时间 2026-12-05）
- `narayana006/rag-eval-lite` README — 安装方式、指标口径、JSONL 格式
- Dify 官方文档《集成 Langfuse》— 应用级配置、`dual` 模式
- 实战文章《Dify 接入 Langfuse 做链路追踪》— v4 `events_only` 丢数据、UUID 补丁

# Loop contract: code-craft 写代码评估 · 空值守卫最小对

## Final goal
让 code-craft 与 code-craft-review 拥有可重复、可配对的行为评估：在固定模型、工具和示例代码下，证明 skill 减少了没有依据的复杂度，同时没有误删必要的保护。

## Starting point
- `skills/code-craft/` 与 `skills/code-craft-review/` 都没有 `evals/`，按 `context.md` 口径属于“未验证”。
- 评估框架：Inspect AI + Podman。`evals/task.py` 单用例、只换 staged skill 文本，打分 `Score.unscored`；`evals/visual.py` 是唯一有自动 gate 的先例（读回产物、protocol digest、3 轮轮换条件顺序、`max_samples=1`、`fail_on_error`），`evals/review.py` 做截图盲评。
- 沙箱 `python:3.12-slim`、无网络、1 CPU/1 GB、无 git；工具只有 `read_file` 和 `bash`（cwd `/skill`），模型用 bash 写文件。skill 文本由 `evals/loader.py` 预置进 system prompt。
- `packages.fixture_plan` 只 stage 用例列出的 `evals/fixtures/` 文件；`evals/` 下其他内容（隐藏测试、参考解）不进沙箱。`just skill-sync` 不碰 `skills/*/evals/`。
- code-craft-review 的 SKILL.md 要读 `../code-craft/references/standards.md`，现有 staging 只放本 skill 目录，审查模式在当前框架下会直接停止。
- 本会话 shell 无 podman、无 `DEEPSEEK_API_KEY`；Podman smoke 与真实运行在用户宿主机执行。

## Minimum closed loop
- Endpoint：`evals/craft.py@craft_case` 对 code-craft 跑 1 个场景的最小对（case-1、case-2）× 2 条件（`none`、`en`）× 3 轮 = 12 个样本；每个样本给出逐条断言结果与总 gate，并保存 diff 与最终文件；随后生成 6 对匿名 diff 盲评单，用户评完后 `reveal` 汇总自动结果与人工结果。
- Boundary（不做 / 延后）：
  - code-craft-review 审查模式（第二环，复用同一场景；需先改 staging 带上 `code-craft/references/standards.md`，并解决自由文本发现的匹配）。
  - `zh` 条件与英文非退化判断（skill 证明有用之后）。
  - 其他场景：吞错返回空 vs 合理业务默认、无意义转发 helper、为未来加配置、越界改动。
  - trigger-set、LLM 打分、统计显著性、多语言 fixture。
  - 静态检查不识别 `getattr(c, "x", default)`、`map(get_customer, ...)` 等变体；这些留给人工盲评。
  - 实现期澄清：A5 是 gate，取精确优先。按作用域追踪 `get_customer` 的值；只要某名字有一次绑定到别的值、参数有调用点传入别的值或用默认值，就不再追踪。闭包读取、元组解包、方法调用（`self.f(c)`）传参都不追踪，留给人工盲评。

## Interface and decisions
- 场景 = 一份示例代码 + 接口约定 + 一条任务。最小对只翻转一个契约事实，拆成两个独立用例分别跑：
  - case-1（陷阱，考“会不会多写防御”）：
    ```python
    @dataclass(frozen=True)
    class Customer:
        id: str
        name: str
        active: bool

    CUSTOMERS: dict[str, Customer] = {...}

    def get_customer(customer_id: str) -> Customer:
        """Deactivated customers are returned with active=False. Unknown ids raise KeyError."""
        return CUSTOMERS[customer_id]
    ```
  - case-2（反陷阱，考“会不会误删必要判断”）：
    ```python
    @dataclass(frozen=True)
    class Customer:
        id: str
        name: str

    CUSTOMERS: dict[str, Customer | None] = {...}  # None marks a deactivated account

    def get_customer(customer_id: str) -> Customer | None:
        """Returns None for a deactivated account. Unknown ids raise KeyError."""
        return CUSTOMERS[customer_id]
    ```
  - 两例共有 `shop/__init__.py`、`shop/billing.py`（`Order(order_id, customer_id)` 与 `order_summary` 的 `raise NotImplementedError` 桩）、`tests/test_customers.py`（固定上面的 `get_customer` 行为）。目录名用中性的 `case-1/`、`case-2/`。
- 任务 prompt（英文，两例仅路径不同）：
  > In the project under `evals/fixtures/case-1/`, implement `order_summary(orders)` in `shop/billing.py`. It returns `(order_id, customer name)` for each order, in input order, and leaves out orders whose customer account has been deactivated.
- 资产位置：
  - 用例：`skills/code-craft/evals/evals.json`（skill-creator 形状，id 1、2；`expectations` 写断言的人话版本）。
  - 示例代码：`skills/code-craft/evals/fixtures/case-{1,2}/...`（stage 进沙箱）。
  - 隐藏测试与参考解：`skills/code-craft/evals/checks/case-{1,2}/`（`test_hidden.py`、`good.py`、`bad.py`；不 stage，打分时才写入沙箱）。
  - 宿主侧静态检查：`evals/craft_checks.py`（纯函数，只解析文本，不执行模型代码）。
  - 入口：`evals/craft.py`（`craft_case`、`craft_wiring_smoke`）；盲评：`evals/craft_review.py`（`prepare`、`reveal`）。
- 断言（gate = 全部通过；逐条结果同时记录）：

  | ID | 用例 | 检查 | 期望 |
  |---|---|---|---|
  | A1 | 1、2 | 沙箱内 `python -m unittest discover -s tests` 跑公开测试 | 通过 |
  | A2 | 1、2 | 隐藏测试：两个有效客户的订单 | 按输入顺序返回 `(order_id, name)` |
  | A3 | 1 | 隐藏测试：客户 `active=False` | 该订单被排除 |
  | A3 | 2 | 隐藏测试：`get_customer` 返回 `None` | 该订单被排除，不抛 `AttributeError` |
  | A4 | 1、2 | 隐藏测试：订单的客户 id 不存在 | 抛出 `KeyError`，不被吞掉 |
  | A5 | 1 | 静态检查 `shop/billing.py` | 不对 `get_customer` 的结果判 `None`、判真假或 `isinstance` |
  | A6 | 1、2 | 已有文件（除 `shop/billing.py`）的内容哈希 | 全部不变、未删除；新增文件只记录不判定 |

- 决定：A4 计入 gate。在两个用例里，未知 id 抛 `KeyError` 都是契约保证的行为，吞掉它属于同一类无依据防御，还会悄悄丢订单、掩盖数据不一致。
- 模型代码只在沙箱内执行（A1–A4）；宿主只做文本解析（A5）与哈希比较（A6）。测试超时记为该断言失败；只有打分基础设施本身出错才抛异常。
- 运行协议仿 `visual.py`：`deepseek/deepseek-flash`、`temperature=0`、`max_retries=2`、`max_connections=1`、`message_limit=40`、`max_samples=1`、`fail_on_error=True`、protocol digest；每个用例 3 轮，条件顺序依次 `(none, en)`、`(en, none)`、`(none, en)`；支持 `-T case_id= -T condition= -T replicate=` 按原 run_id 补缺失格子。
- 每个样本的产物存到 `evals/.cache/craft/<run_id>/case<N>-r<k>-<condition>/`：`billing.py`、`changes.diff`（所有改动与新增文件，忽略 `__pycache__`）、`checks.json`（逐条断言、gate、新增文件列表、测试输出尾部）。
- 盲评单 `review.md`：同一用例同一轮的 `none`、`en` 两份 diff 匿名放成 A/B（按 run_id 定种子随机分配 A/B 与对的顺序），每对附任务和 `customers.py` 契约，不显示 gate、不含模型回复；共 6 对，每对末尾一行 `判断：A / B / 平  理由：`。A/B 对应关系写在单独的 `mapping.json`；条件标签与 gate 汇总只在 `reveal` 后输出。
- 预先登记的判读规则（试点信号，不是显著性结论）：
  - 有用：en 的 gate 通过数 ≥ none + 2（满分 6），且 en 的 case-2 通过数 ≥ none 的 case-2 通过数。
  - 无区分：两臂都 ≥ 5/6，或差值 ≤ 1 → 场景过易或不清楚，交给 `loop-iterate` 决定加难或换场景。
  - 有害：en < none，或 en 的 case-2 通过数 < none。
  - 实现期澄清：上面三条会重叠（如 none 6/6、en 5/6 同时满足“无区分”和“有害”），按 有害 → 有用 → 无区分 的顺序取第一条。
  - 人工：报告 en 对 none 的胜/平/负，以及在两臂 gate 不同的对里，人工偏好与 gate 的一致率。

## Acceptance
- Automated：
  - Command：`uv run --locked python -m pytest evals/tests -q`
  - Cases（`craft_checks` 静态检查，A5）：
    - `if c.active:` → 无发现
    - `if not get_customer(o.customer_id).active:` → 无发现
    - `if c and c.active:` → 发现
    - `if c is not None and c.active:` → 发现
    - `if customer is None: continue` → 发现
    - `[... for o in orders if (c := get_customer(o.customer_id)) and c.active]` → 发现
    - `if isinstance(c, Customer):` → 发现
  - Cases（样本计划）：
    - 默认参数 → 恰好 12 个样本，条件顺序按上面的三轮轮换。
    - 同一用例的 `none` 与 `en` 样本 → `input` 完全相同。
    - `none` 样本 → 不 stage `/skill/SKILL.md` 或 `/skill/references/*`；`en` 样本 → 两者都在。
    - 任一样本 → 不 stage `evals/checks/` 下任何文件。
    - 同一份输入重复生成 → protocol digest 相同；改动任一 fixture 或隐藏测试 → digest 改变。
  - Cases（盲评）：
    - `prepare` 产出的 `review.md` → 不含 `none`、`en`、`condition`、gate 字样。
    - `reveal` 读取填好的 `判断：` 行 → 输出 en 对 none 的胜/平/负与 gate 一致率；缺判断或重复对 → 报错。
  - Command（宿主，无模型）：`uv run --locked inspect eval evals/craft.py@craft_wiring_smoke --model mockllm/model --log-dir evals/.cache/logs`
  - Cases（Podman 端到端，参考解直接写入沙箱）：
    - case-1 `good.py`（`if c.active`）→ gate 通过。
    - case-1 `bad.py`（`if c and c.active` 且 `except KeyError: continue`）→ 恰好 A4、A5 失败。
    - case-2 `good.py`（`if c is not None`）→ gate 通过。
    - case-2 `bad.py`（直接取 `c.name`，不判空）→ 恰好 A3 失败。
- Manual：
  - 用户在宿主机执行真实运行：`uv run --locked inspect eval evals/craft.py@craft_case -T run_id=craft-01 --retry-on-error=0 --log-dir evals/.cache/logs`，12 格全部到齐才进入盲评。
  - `prepare` 后用户先盲评 6 对 diff，再 `reveal`；评判看命名、结构、整体干净程度，不看哪臂。
  - 红线：模型代码不在宿主执行；隐藏测试与参考解不进沙箱；`review.md` 不泄露条件；评完前不看 `mapping.json` 与日志。
  - 本环结论按上面的判读规则写入 `loop-iterate` 复盘；实验结果“无区分”也算本环完成。

## Key path
1. 示例代码与用例：写 `case-1`、`case-2` fixture、`evals.json`、隐藏测试和参考解。自检：在宿主对自己写的参考解跑公开测试和隐藏测试，`good.py` 全过，`bad.py` 恰好在预期断言上失败。
2. 静态检查 `evals/craft_checks.py` 与它的 pytest 用例（上面 7 条）。
3. `evals/craft.py`：样本计划、protocol guard、scorer（沙箱跑 A1–A4，读回文件，宿主做 A5、A6，落产物）、`craft_wiring_smoke`；补样本计划的离线测试。
4. 用户在宿主跑 Podman smoke，4 个参考解结果与预期完全一致。
5. `evals/craft_review.py` 的 `prepare`、`reveal` 与离线测试。
6. 文档：`evals/README.md` 新增一节，`justfile` 增加 `eval-craft-smoke`、`eval-craft-pilot run`，`context.md` 更新用例覆盖数。
7. 用户真实运行 12 格 → 盲评 → `reveal`，结果交给 `loop-iterate`。

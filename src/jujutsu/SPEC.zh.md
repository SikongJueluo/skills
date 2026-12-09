---
name: jujutsu
description: "**必读** — 在任何 git/VCS 操作（提交、状态、分支、推送、修改历史层）前第一时间激活，尤其在 HEAD 游离时。只要存在 `.jj/`，这就是 Jujutsu (jj) 仓库，直接执行 git 命令可能破坏状态。内含 Agent 非交互安全规则、核心工作流，以及历史层编辑与工作区参考入口。"
allowed-tools: Bash(jj *), Bash(git check-ignore *)
---

# Jujutsu (jj) 版本控制

本技能用于在 Jujutsu（兼容 Git、提交可变、自动 rebase 的 VCS）仓库中安全作业。基于 **jj v0.46.0** 验证，其他版本命令参数可能略有差异。

## 按需查阅的参考文档

- **修改已有历史层（非顶端提交）**：对历史层执行 `jj edit`、`squash`、`split`、`restore`、`abandon`，或修正已描述提交的内容前，先读 [历史层编辑安全规程](references/layer-edit.md)（工作副本快照陷阱、大体积未忽略文件、回到顶端与回滚）。
- **多工作副本（Workspaces）**：需要并行多目录工作副本或处理 `stale working copy` 时，读 [Workspaces 参考](references/workspaces.md)。

## Agent 硬约束

1. **单写入者**：一次只发一条 jj 命令，等它退出再发下一条。只读命令也会触发工作副本快照，严禁并行执行 jj 命令。
2. **始终禁分页与着色**：输出类命令一律带 `--no-pager --color=never`，避免拉起交互分页器挂死或产生控制字符：
   ```bash
   jj --no-pager --color=never log
   jj --no-pager --color=never diff --git
   jj --no-pager --color=never show <change-id>
   ```
3. **全程非交互**：
   - 提供提交说明一律用 `-m "..."` 或 `jj describe --stdin`；
   - 批量改写（`jj squash`、`jj describe`）容易拉起 `EDITOR` 导致挂死：用 `--use-destination-message` 保留目标描述后再单独 `jj describe --stdin`，或设 `JJ_EDITOR=true`；
   - 不用交互参数或交互命令（禁用 `jj squash -i`、不带路径的 `jj split`、`jj resolve`）。
4. **describe 之后立刻开新层**：写完一层并用 `jj desc -m "..."`（或 `jj describe --stdin`）描述后，紧接着执行 `jj new`。`jj describe` 只改文字、不隔离内容；继续在已描述的 `@` 上写文件会把下一项改动混进那一层。动手加新文件前如果当前 `@` 已有描述，先 `jj new`。
5. **改完复核与清空层**：每次 `squash`、`abandon`、`rebase`、`restore`、`describe` 后，跑 `jj st` 和 `jj --no-pager --color=never log` 确认结果，并确认没有残留多余空层随推送进入历史。

## 核心概念

- **工作副本即提交**：当前工作目录本身就是一个提交（`@`）。每次运行 jj 命令都会自动快照变更，没有暂存区，不需要 `jj commit`。
- **提交可变**：提交创建后可自由改写描述、`squash`、`split`、`absorb`、`rebase`，后代会自动 rebase。
- **Change ID 与 Commit ID**：优先使用稳定的 **Change ID**（如 `tqpwlqmp`），改写后不变；Commit ID（如 `3ccf7581`）随内容变化。
- **常用 Revsets**（配合 `-r` 使用，如 `jj --no-pager log -r 'trunk()..@'`）：
  - `@` 当前工作副本提交；`@-` 父提交
  - `::@` `@` 及全部祖先；`@::` `@` 及全部后代
  - `trunk()..@` 主干到 `@` 之间的分支提交
  - `bookmarks()` 所有带书签的提交

## 高频工作流

### 开始与提交

先用 `jj st` 确认当前 `@` 为空且未描述；否则先 `jj new` 开新层。一次只做一件事，保持提交原子化：

```bash
jj new -m "Add validation to user input forms"
# ... 编辑文件，变更自动快照进 @ ...
jj st
# 完成后立刻开空层隔离后续工作
jj new
```

若改动完成后再补描述，执行 `jj desc -m "..."` 后紧跟 `jj new`。

### 查看历史与 Diff

```bash
jj --no-pager --color=never log
jj --no-pager --color=never log -p
jj --no-pager --color=never show <change-id>
jj --no-pager --color=never diff --git
```

**注意**：`jj diff` 默认输出并排行号格式（如 `26   26:`），那是正常输出而非损坏；但为避免误读，**一律加 `--git`** 获取标准 `+`/`-` 统一 diff。

### 移动与整理提交

```bash
# 新建空提交
jj new
jj new -m "Commit message"

# 跳转到已有提交（改动历史层前必读 references/layer-edit.md）
jj edit <change-id>
jj prev -e
jj next -e

# 把当前提交并入父提交（非交互保留目标描述）
jj squash --use-destination-message

# 按路径拆分提交（必须同时提供 -m 和路径）
jj split -m "Add search" src/search.txt

# 自动把改动吸收到对应祖先提交
jj absorb

# 丢弃提交（后代自动 rebase 到其父提交）
jj abandon <change-id>

# 用新提交反向撤销某提交（jj backout 已移除）
jj revert -r <change-id> -B @

# 撤销/重做与操作日志恢复
jj undo
jj redo
jj --no-pager --color=never op log
jj op restore <operation-id>

# 变基（-o 即 --onto；旧参数 -d 已弃用）
jj rebase -o <destination>                  # 变基当前分支
jj rebase -r <change-id> -o <destination>   # 仅变基单个提交
jj rebase -s <change-id> -o <destination>   # 变基该提交及所有后代
jj rebase -o main                           # 变基到主干
```

### 还原文件与 Fileset 引号

```bash
jj restore                            # 还原整个工作副本到父提交
jj restore path/to/file.txt           # 还原指定文件
jj restore --from <change-id> path/to/file.txt
```

jj 将路径参数按 fileset 语法解析：路径含括号会报错，前导 `~` 表示“除此以外的一切”（`jj restore ~scratch.txt` 会还原除它之外的所有文件）。含特殊字符的路径必须包成 `'file:"..."'`：

```bash
jj restore 'file:"docs/notes (draft).md"' 'file:"~scratch.txt"'
```

### Bookmarks（分支）

```bash
jj bookmark create my-feature -r @
jj bookmark move my-feature --to <change-id>
jj --no-pager --color=never bookmark list
jj bookmark delete my-feature
```

### Git 集成与推送

```bash
jj git clone <url>
jj git init --colocate
jj git fetch                          # 或 --remote <name> / -b <branch>
jj rebase -o main
```

**仅限 colocated 仓库（同时存在 `.jj/` 和 `.git/`）**：非 colocated 仓库严禁执行 git 命令。在 colocated 仓库确需切到 git 操作时，先确保 `jj st` 干净，再执行 git 命令，完成后用 `jj edit <change-id>` 回到 jj；下一次 jj 命令会自动同步 git 变更。

**推送前核对**：
1. 仅在用户明确要求推送时执行；
2. 书签不会随新提交自动前移，推送前必须显式推进书签：
   ```bash
   # 推荐（jj 0.39+）：把 @ 后面最近的书签推进到 @
   jj bookmark advance
   # 若 @ 是空工作副本（如 jj new 之后），推进到 @-，否则 jj 拒绝推送无描述空提交
   jj bookmark advance --to @-
   # 或指定书签
   jj bookmark move my-feature --to @-
   jj git push -b my-feature
   ```
   `advance` 只向前移动，误推进用 `jj undo` 撤销；若尚无书签，先 `jj bookmark create <name> -r @-`。

### 冲突处理

jj 允许提交包含冲突。严禁使用交互式 `jj resolve`：先运行 `jj st` 定位冲突文件，直接编辑文件移除冲突标记，再跑 `jj st` 验证冲突已清零。

## 速查表

| 操作 | 命令 |
|------|------|
| 写/改描述 | `jj desc -m "message"` / `jj describe --stdin` |
| 看状态 | `jj st` |
| 看历史 | `jj --no-pager --color=never log` |
| 看 diff | `jj --no-pager --color=never diff --git` |
| 开新层 | `jj new` / `jj new -m "message"` |
| 编辑层 | `jj edit <id>`（先读 `references/layer-edit.md`） |
| 合并到父层 | `jj squash --use-destination-message` |
| 按路径拆分 | `jj split -m "message" <paths>` |
| 自动吸收 | `jj absorb` |
| 变基 | `jj rebase -o <destination>` |
| 丢弃提交 | `jj abandon <id>` |
| 反向撤销 | `jj revert -r <id> -B @` |
| 撤销上一步 | `jj undo` / `jj op restore <op-id>` |
| 还原文件 | `jj restore [paths]` |
| 拉取远端 | `jj git fetch` |
| 推进书签 | `jj bookmark advance`（`@` 为空时加 `--to @-`） |
| 推送书签 | `jj git push -b <name>` |

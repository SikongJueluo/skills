# Workspaces 参考

**Workspace** 是一个工作副本及其关联仓库。单个仓库可以有多个 workspace——各自拥有独立的工作目录和工作副本提交（`@`），共享同一套提交、操作日志与书签，相当于 `git worktree`。

适用于一边跑长耗时构建或测试、一边在另一目录编辑的场景。更高级的用法参见[官方文档](https://docs.jj-vcs.dev/latest/working-copy/#workspaces)。

## 常用命令

```bash
# 新建 workspace（默认名取目录名，默认父提交为当前 @ 的父提交）
jj workspace add ../my-tests
jj workspace add --name tests -r <change-id> ../my-tests

# 查看与定位
jj --no-pager --color=never workspace list
jj workspace root [--name <ws>]

# 移除（不会删除磁盘目录，需另行 rm）
jj workspace forget [<ws>]

# 重命名当前 workspace
jj workspace rename <new-name>
```

在 `jj log` 中，每个 workspace 的 `@` 显示为 `<workspace-name>@`。

## 关键语义

- **默认隔离**：`jj workspace add` 会给新 workspace 建一个全新的空提交；不同 workspace 初始不共享 `@`，磁盘文件也不实时镜像。
- **在命令边界同步**：每次执行 jj 命令都会快照当前 workspace 文件并读取操作日志，从而看到其他 workspace 的提交与书签；后台没有文件系统监听器。
- **Stale working copy**：若另一个 workspace 改写了当前 workspace 的 `@`（如 `squash`、`rebase`、`abandon`），或命令中途被中断，jj 会拒绝后续命令，直到运行 `jj workspace update-stale`。
- **共享 `@` 风险高**：`jj edit <id>` 允许两个 workspace 指向同一个提交而不报警告。其中一方改写后，另一方会变 stale；若 stale 一方还有未快照的编辑，`update-stale` 会产生**分叉提交**（相同 Change ID，在 `jj log` 中显示为 `xyz??`）。除非两边都只读，否则不要共享 `@`。

## Agent 约束

- `jj workspace list` 始终加 `--no-pager --color=never`。
- 严禁 `jj edit` 已被其他 workspace 占作 `@` 的提交——这是意外分叉的主要原因。
- 删除 workspace 目录前先执行 `jj workspace forget <name>`，不要只 `rm -rf`。

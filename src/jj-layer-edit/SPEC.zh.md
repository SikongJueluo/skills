---
name: jj-layer-edit
description: 修改 Jujutsu 已有层（非顶端提交）前的安全检查与操作顺序：工作副本快照陷阱、大体积未忽略文件、单写入者纪律、改完的验证与回滚。用于对历史层执行 jj edit / squash / split / restore / abandon，或需要修正已描述提交的内容时。
argument-hint: "[要修改的层：change-id | revset | @-]"
allowed-tools: Bash(jj *), Bash(git check-ignore *)
---

# jj-layer-edit

修改已有层。jj 在每条命令前都会把工作副本快照进 `@`，所以“跳到某一层改一点东西”并不只是跳转；不知道这一点时，磁盘上不相干的文件会跟着进那一层。

## 硬约束

* **单写入者**：一次只发一条 jj 命令，等它退出再发下一条。只读命令也会触发快照，不能并行。
* **只改自己的层**：目标层已有描述时先停下确认——那记录的是别人的工作。改它等于重写它并 rebase 所有后代。
* **先只读确认，再动手**：改动前用一条日志命令看清目标层是否为空、是否已描述。
* 始终传 `--no-pager` 和 `--color=never`，避免输出挂住或无法阅读。

* **非交互**：批量改写（`jj squash`、`jj describe`）会拉起描述编辑器，`EDITOR` 指向 vim 时整条命令挂住。用 `--use-destination-message` 保留目标描述、再单独 `jj describe --stdin` 写合并后的描述；或设 `JJ_EDITOR=true`。
* **改完回到顶端**：`jj edit <层>` 之后必须 `jj new <原顶端>`；停在链中间再 `jj new` 会造出兄弟分叉，上面所有提交流失。
* **新文件先开层**：动手加新文件前先 `jj new`；当前 `@` 已经描述过时直接写文件，会把新东西叠进那一层。`jj describe` 只改描述、不隔离内容——叠错了就 `mv` 出文件、恢复描述、再 `jj new` 放回来。
* **收尾看空层**：`jj squash`、`jj abandon`、`jj describe` 之后跑一次 `jj log`，确认没有多余的空提交；空层会随推送进入历史。
* **describe 之后立刻开新层**：改完一层就 `jj describe`，紧接着 `jj new`；在已描述的 `@` 上继续写文件，会把下一件事叠进已记录的那一层——`jj describe` 只改文字，不隔离内容。本轮因为这步漏了，复盘和 AGENTS.md 混进同一个提交两次。
* **describe 之后立刻开新层**：改完一层就 `jj describe`，紧接着 `jj new`；在已描述的 `@` 上继续写文件，会把下一件事叠进已记录的那一层——`jj describe` 只改文字，不隔离内容。本轮因为这步漏了，复盘和 AGENTS.md 混进同一个提交两次。
## 快照陷阱

`jj edit <祖先>` 实际做两件事：把当前 `@` 的全部内容快照下来，然后切到目标层。若彼时磁盘上有未被忽略的文件（下载的资产、构建产物、临时脚本），它们会进入**目标层**，而且：

- `jj diff -r <目标层>` 看得见；
- `jj diff -r <目标层>::@` **看不见**（它们已经在祖先里了）；
- 日常 `jj st` 也不会提示。

预防：

- 改动前 `jj st` 必须是干净的；有未忽略的大目录，先把它移出工作副本，改完再放回。
- 忽略规则属于**层**：`.gitignore` 在子层时，跳到父层后同一批文件可能重新变成未忽略。改最底下的层时按“磁盘上什么都没有”来准备。
- 仓库的 `.gitignore` 若由工具生成（devenv 的 `integrations.gitnr`、脚手架等），手改会在下次生成时消失；规则要加进生成器配置。

事后自查，至少跑一条：

```
jj file list -r <目标层> <可疑目录>
jj diff -r <目标层> --stat
```

## 操作顺序

1. **只读确认目标**：
   ```
   jj --no-pager --color=never log -r '<目标>' --no-graph \
     -T 'change_id.short() ++ " | empty=" ++ empty ++ " | " ++ description.first_line() ++ "\n"'
   ```
2. `jj edit <目标>`，改内容；用 `jj diff -r <目标>` 复核改动范围。
3. **把工作副本放回原处**：`jj new <原来的 @ 或顶端层>`。不要停在已描述的层上继续堆新工作。
4. **验证链**：
   ```
   jj --no-pager log -r '<底层>::@'
   ```
   确认提交顺序、描述都没丢，再对受影响的层跑对应测试。

## 回滚

- 精确还原若干路径：`jj restore --from @- <path>`；这会把该层新增的文件从磁盘删掉。
- 撤销最后一条 jj 命令：`jj undo`。它一次只撤一条，连续操作要连着 undo，并且不要和文件系统的手工修改混在一起。
- `jj abandon`、`jj new`、`jj rebase` 不是恢复手段；出现分叉或并发写入报告时停下来报告。

## 真实事故

一次改动契约层前，工作副本里留着一份 52 MB 的下载资产。`jj edit` 把它快照进了契约层，`jj diff -r <契约层>::@` 完全看不到，最后靠 `jj file list -r <契约层> data` 才发现，只能再 `jj restore --from @-` 清掉并 rebase 全部后代。全仓库搜索“为什么提交里有二进制”比事后修历史便宜得多。
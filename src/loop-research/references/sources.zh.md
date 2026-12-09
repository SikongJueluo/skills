# 权威文档入口表

调研对应生态的接口、配置项或版本行为时，先查本表定位一手查询入口和本地自查方式。

## Nix 生态

| 工具 / 生态 | 权威查询入口 | 本地自查 / 补充提示 |
|---|---|---|
| NixOS Options | <https://search.nixos.org/options> | `man configuration.nix`；优先核对当前 channel/flake 版本 |
| NixOS Packages | <https://search.nixos.org/packages> | `nix search nixpkgs <name>` |
| Home Manager Options | <https://home-manager-options.extranix.com/> · <https://nix-community.github.io/home-manager/options.xhtml> | `man home-configuration.nix`；注意区分 `release-xx.xx` 与 `unstable` |
| NixOS / Home Manager / Flake 聚合查询 | <https://mynixos.com/> | 适合一次横查 NixOS 与 Home Manager 同名模块选项 |
| Nix 内置与 `lib` 函数 | <https://noogle.dev/> | `nix repl` 中直接验证表达式与 `lib` 函数签名 |
| devenv | <https://devenv.sh/reference/options/> · <https://devenv.sh/> | 本地运行 `devenv info` 或查看锁定版本的 `devenv` 源码模块 |

## Python 工具链

| 工具 / 生态 | 权威查询入口 | 本地自查 / 补充提示 |
|---|---|---|
| uv | <https://docs.astral.sh/uv/> · CLI: <https://docs.astral.sh/uv/reference/cli/> · 配置: <https://docs.astral.sh/uv/reference/settings/> | `uv <subcommand> --help`、`uv --version` |
| Ruff | <https://docs.astral.sh/ruff/> · 配置: <https://docs.astral.sh/ruff/settings/> · 规则: <https://docs.astral.sh/ruff/rules/> | `ruff rule <CODE>`、`ruff config` |

## 前端框架

| 工具 / 生态 | 权威查询入口 | 本地自查 / 补充提示 |
|---|---|---|
| Vue 3 | <https://vuejs.org/api/> · <https://vuejs.org/guide/> | 核对 `package.json` 锁定版本；优先查 `vuejs.org` 而非旧版 `v2.vuejs.org` |
| React | <https://react.dev/reference/react> · <https://react.dev/learn> | 优先查 `react.dev`（新版文档），不引用已归档的 `legacy.reactjs.org` |

## 版本控制

| 工具 / 生态 | 权威查询入口 | 本地自查 / 补充提示 |
|---|---|---|
| Jujutsu (jj) | <https://docs.jj-vcs.dev/latest/> · Revsets: <https://docs.jj-vcs.dev/latest/revsets/> · Filesets: <https://docs.jj-vcs.dev/latest/filesets/> · 配置: <https://docs.jj-vcs.dev/latest/config/> | `jj help <cmd>`、`jj --version` |

## 维护约定

每次在调研中从用户处获得新的常用权威入口，经确认后按生态归类追加到本表（保留精确查询 URL 与本地自查命令），同步更新对应英文参考文件。

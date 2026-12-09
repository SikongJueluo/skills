# Authoritative Source Directory

Consult this directory before searching broadly for an ecosystem's APIs, configuration options, or version-specific behaviour.

## Nix ecosystem

| Tool / Ecosystem | Authoritative lookup portals | Local introspection / notes |
|---|---|---|
| NixOS Options | <https://search.nixos.org/options> | `man configuration.nix`; match the active channel or flake pin |
| NixOS Packages | <https://search.nixos.org/packages> | `nix search nixpkgs <name>` |
| Home Manager Options | <https://home-manager-options.extranix.com/> · <https://nix-community.github.io/home-manager/options.xhtml> | `man home-configuration.nix`; check `release-xx.xx` vs `unstable` |
| NixOS / Home Manager / Flake combined | <https://mynixos.com/> | Useful for cross-checking NixOS and Home Manager modules side by side |
| Nix builtins & `lib` functions | <https://noogle.dev/> | Test expressions and `lib` signatures directly in `nix repl` |
| devenv | <https://devenv.sh/reference/options/> · <https://devenv.sh/> | Run `devenv info` or inspect the pinned `devenv` module source locally |

## Python toolchain

| Tool / Ecosystem | Authoritative lookup portals | Local introspection / notes |
|---|---|---|
| uv | <https://docs.astral.sh/uv/> · CLI: <https://docs.astral.sh/uv/reference/cli/> · Settings: <https://docs.astral.sh/uv/reference/settings/> | `uv <subcommand> --help`, `uv --version` |
| Ruff | <https://docs.astral.sh/ruff/> · Settings: <https://docs.astral.sh/ruff/settings/> · Rules: <https://docs.astral.sh/ruff/rules/> | `ruff rule <CODE>`, `ruff config` |

## Frontend frameworks

| Tool / Ecosystem | Authoritative lookup portals | Local introspection / notes |
|---|---|---|
| Vue 3 | <https://vuejs.org/api/> · <https://vuejs.org/guide/> | Check pinned version in `package.json`; use `vuejs.org` instead of `v2.vuejs.org` |
| React | <https://react.dev/reference/react> · <https://react.dev/learn> | Prefer `react.dev` over archived `legacy.reactjs.org` |

## Version control

| Tool / Ecosystem | Authoritative lookup portals | Local introspection / notes |
|---|---|---|
| Jujutsu (jj) | <https://docs.jj-vcs.dev/latest/> · Revsets: <https://docs.jj-vcs.dev/latest/revsets/> · Filesets: <https://docs.jj-vcs.dev/latest/filesets/> · Config: <https://docs.jj-vcs.dev/latest/config/> | `jj help <cmd>`, `jj --version` |

## Maintenance rule

Whenever the user supplies a new authoritative portal during research, offer to append it under the matching ecosystem (with exact lookup URLs and local introspection tips) and keep both the Chinese source and English reference in sync.

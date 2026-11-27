---
name: git-commit-and-push
description: 把本地改动按逻辑分组提交并推送到远程仓库时使用。覆盖工作区盘点、运行产物与临时文件甄别、Conventional Commits 分组提交、推送前核对与推送验证；适用于 Windows + git-bash/PowerShell 环境。
---

# 提交本地更改并推送

## 适用场景

用户提出「把本地更改提交到远程仓库」「提交并推送」「commit and push」等请求时。目标是把**有意的改动**分组提交并推送，而不是无差别 `git add -A`。

## 工作流程

### 1. 盘点工作区（一次性并行查询）

```
git status --short
git diff --stat
git log --oneline -8
git rev-parse --abbrev-ref HEAD
git remote -v
git rev-parse --abbrev-ref --symbolic-full-name @{u}
```

- 用 `--short` 和 `--stat` 控制输出量；不要对全仓做大范围 `find` / `du -sh`。
- 记录当前分支与上游。若无上游（`NO_UPSTREAM`），推送时用 `git push -u origin <branch>`。
- 未跟踪文件用 `git status --porcelain --untracked-files=all <path>` 展开后再判断。

### 2. 甄别不应提交的文件

常见本地运行产物，默认不提交（除非项目明确要求）：

| 类型 | 示例 |
| --- | --- |
| 工具运行配置/缓存 | `Ultralytics/`（settings.json、字体） |
| 编辑器/Office 临时文件 | `~$xxx.docx` 锁定文件 |
| 未被任何文档引用的截图素材 | `docs/picture/` 下的临时截图 |
| 凭证与密钥 | 已被 `.gitignore` 覆盖时不要强行 `-f` |

先读 `.gitignore`，再用 `git check-ignore -v <path>` 复核。**注意：没有匹配时退出码为 1，会使 `&&` 之后的命令中断**，可分开执行或忽略其退出码。

用 `grep` 工具检查待提交代码是否含硬编码凭证关键词（`password`、`access_key`、`secret_key`、`token`）。从标准输入读取口令的实现可以提交。

### 3. 按逻辑分组提交

一次提交一个逻辑变更，信息用 Conventional Commits：`type(scope): 中文摘要`。

典型分组：
- 训练/推理代码 + 对应测试
- 数据工具链（可按 dataset / training 拆分）
- 文档与导航更新
- 技能或依赖快照

每组显式 `git add <文件列表>`，然后 `git diff --cached --name-only` 核对暂存内容，再 `git commit -m "..." -m "..."`（标题 + 正文说明改动与边界）。

- 中文路径用双引号包裹。git 输出会显示八进制转义，属正常现象，不必改名。
- 工作区可能同时存在其他会话或工具产生的改动；只暂存本次任务明确涉及的文件，其余保持原状，并在汇报中单列，不擅自 stash、恢复或提交。
- `git add` 大量文件可能较慢；给足超时，若转入后台 shell，先确认暂存完成（`git diff --cached --name-only | wc -l`、`.git/index.lock` 不存在），再提交，并主动 `kill_shell`。
- 提交信息中只陈述实际完成的事；探索性脚本要写明「不代表正式效果验收」。

### 4. 提交后核对与推送

```
git status --short
git log --oneline -7
git push origin <branch>
```

- 推送前确认剩余未跟踪项只有第 2 步判定为不提交的文件。
- 推送范围可能包含此前未推送的旧提交，这是正常的，不要 force push。
- 推送后核对输出中的 `旧..新 <branch> -> <branch>`。
- 汇报时列出每个提交哈希与摘要，并说明未提交项及原因。

## Windows 环境注意事项

- `find . -type f -size +1M`、`du -sh <大目录>` 在 git-bash 下常会超时挂后台。优先用 git 自身命令（`git status`、`git ls-files`）或直接 `ls -la` 小目录。
- `git add` 触发 CRLF→LF 警告是正常的，不要为此改换行配置。
- 不要使用 `git add -A` 配合后续 `reset` 排除文件的方式；直接按路径分组添加更安全。

## 禁止事项

- 不提交凭证、密钥、`.env`、权重、原始数据、检查点、运行日志。
- 不 force push，不重写已推送历史。
- 不把未运行的测试说成已通过；只声明实际执行过的检查（如 `py_compile`、指定测试）。
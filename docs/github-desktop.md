# 用 GitHub Desktop 上传 dsh_code

本地仓库已经准备好：`D:\graduation_project\dsh_code`，分支为 `main`，已有一次本地提交。
这一步不需要重新执行 `git init`，也不需要把文件复制到别处。

## 你在桌面端要做的 5 步

1. **打开 GitHub Desktop 并登录**。如果是第一次用：`File → Options → Accounts → Sign in`，
   会在浏览器里登录你的 GitHub 账号（账号是 `Lxin7`）。
2. **添加本地仓库**：`File → Add local repository…`，选择
   `D:\graduation_project\dsh_code`。如果出现提示说它已经是 Git 仓库，直接继续。
3. 在左侧确认分支是 `main`，且中间显示 `No local changes`（说明代码和论文已经提交好）。
4. 点击顶部的 **Publish repository**：
   - Repository name 建议填 `RAG-Diabetes-Screening-Agent`（或你喜欢的名字）；
   - **勾选 `Keep this code private`**（建议先保持私有；论文封面的姓名、学号、学院、专业、班级、指导教师已清空，请不要在公开版本中补填个人身份信息）；
   - 不要勾选 “Initialize this repository with a README”（本地已经有文件）；
   - 点击 `Publish repository`。这一步会创建远程仓库并推送全部提交。
5. 发布完成后：`Repository → View on GitHub` 可以打开仓库。把仓库地址发给我，
   如果之后想公开，确认之后再在 GitHub 仓库的 `Settings → General → Change visibility` 里改。

> 不要用旧的 `Lxin7/Diabetes_Screening_Intelligent_Agent` 仓库覆盖提交：它的内容与本次
> 系统不同。若必须复用旧仓库，请先告诉我，我会先核对旧仓库再决定安全的推送方式。

如果看不到 `Publish repository`：先在 `Repository → Repository settings` 确认没有远程地址，
或在 `Fetch origin` 旁边点 `Publish`。如果是登录失效，退出后重新在浏览器登录一次。

## 这些文件会上传 / 不上传

- **会上传**：`app/`、`scripts/`、`tests/`、`data/processed/`、`artifacts/`、`docs/`、
  `thesis/`（含论文初稿、图表、生成脚本，不含学校模板源）、`README.md` 等源码和派生产物。
- **不会上传**：`data/raw/` 的 NHANES 压缩包、`data/` 下的原始 PDF/教材/旧文档、
  `instance/` 的本地数据库、`.venv-verify/`、`research/`。它们由 `.gitignore` 排除，
  不进入 GitHub。
- 知识片段来自公开指南和教材的选定章节，属于自动抽取、尚未经医学专业复核；
  原始 PDF 有版权，不应随手改成公开仓库上传。
- 学校论文模板和 PDF 不进入仓库：生成论文前用环境变量 `THESIS_TEMPLATE` 指向本地私有模板，
  需要提交学校时请在私有副本中补填学校要求的身份字段，不要把含个人信息的版本推送到公开仓库。

## 以后修改了代码怎样再次上传

GitHub Desktop 会自动发现 `D:\graduation_project\dsh_code` 里的改动：

1. 左侧 `Changes` 里检查改动（确认没有把密钥或原始 PDF 加进去）；
2. 左下角 Summary 写一句改动说明，点击 `Commit to main`；
3. 点击顶部的 `Push origin`。

本地的启动方式和测试命令见仓库根目录的 `README.md`。演示账号只在本地有效，
不要把 `.env`、修改后的 `SECRET_KEY` 或 `instance/*.db` 提交到公开仓库。

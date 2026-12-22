# 本地数据说明

该目录中的原始 PDF、教科书和开题文档只留在本地，不进入 Git 仓库：

- `2025 国家基层糖尿病防治管理指南（2025）.pdf`：v0.1 主知识源，PDF 共 18 页。
- `内科学 （第10版）.pdf`：只抽取糖尿病相关章节（PDF 第 755–781 页）。
- 其他教材/文档：只作后续补充或背景，不进入初版知识库。

已生成并纳入版本管理的派生数据：

- `processed/nhanes_2017_2018_risk_cohort.csv`：NHANES 2017–2018 成人分析队列（2284 行）。
- `processed/nhanes_risk_dictionary.json`：纳排标准、标签定义、限制。
- `processed/kb_chunks.json`：223 个带来源和页码的知识片段。
- `processed/kb_sources.json`：两个知识来源的元数据。
- `processed/curated_kg.json`：12 条人工整理、带原文出处的图谱关系。
- `processed/retrieval_queries.json`：18 条初版关键词检索评测查询。

重建方式见仓库根目录的 README。

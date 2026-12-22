# 糖筛助手：基于 RAG 的糖尿病辅助筛查 Agent 系统（初版）

本科毕业设计《基于RAG的糖尿病辅助筛查agent系统的设计与实现》的本地可运行初版。

系统使用 Flask + SQLAlchemy + SQLite 运行在一台电脑上，不依赖 Docker、PostgreSQL、Neo4j 或在线大模型。初版重点是把 **健康档案 → 风险预测 → 个性化方案 → 有证据的问答 → 管理端复核与评测** 走通，并把限制写清楚。

> 仅用于毕业设计教学和本地演示，不是医疗器械或临床诊断系统。真实医疗决策请咨询执业医生。

## 一键启动（Windows）

```powershell
cd D:\graduation_project\dsh_code
python -m pip install -r requirements.txt
python run.py
```

打开 <http://127.0.0.1:5000>。首次启动会自动建 SQLite 数据库、导入知识片段、图谱和两个演示账号：

| 账号 | 密码 | 角色 |
|---|---|---|
| `demo` | `demo123` | 普通用户（已有模拟档案：52 岁男性、BMI 29.7、空腹血糖 7.2、血压 142/92） |
| `admin` | `admin123` | 管理员 |

两个账号只用于本地演示。正式部署前必须修改密码和 `SECRET_KEY`。数据库默认在 `instance/diabetes.db`（已加入 `.gitignore`）。

运行测试：

```powershell
python -m unittest discover -s tests -v
```

## 已经实现的功能

### 普通用户

- **健康档案**：年龄、性别、身高、体重、空腹血糖、收缩压、舒张压、家族史、饮食习惯、运动习惯和活动水平；可随时修改并覆盖最近一次测量。
- **风险预测**：使用 NHANES 2017–2018 成人数据训练的初版 Logistic Regression 基线，输出低/中/高风险、概率和按个人输入计算的模型贡献因素。
- **个性化健康方案**：结合风险等级、BMI、血糖、血压和活动水平，给出能量摄入估算、饮食建议、运动清单、监测提示；每条建议有依据说明。
- **RAG 问答**：对已载入的 2025 年基层糖尿病防治管理指南和《内科学（第10版）》相关章节做中文关键词/BM25 检索，回答为带页码的原文摘录，附少量人工整理的知识图谱关系。
- **证据不足即拒答**：检索覆盖度不足、个人用药/停药/剂量问题、急症、妊娠/儿童等特殊人群问题不输出实质回答，自动生成管理端复核记录。
- **历史记录**：保存问题、回答、来源引用、拒答原因和时间。

### 管理端

- 知识文档与片段的新增、修改、删除，支持上传或粘贴 JSON 数组批量导入。
- 人工复核队列：查看拒答问题、标记 reviewed/dismissed、填写管理员备注。
- 风险模型评测页：Accuracy、Sensitivity、Specificity、F1、AUROC、Average Precision、Brier、混淆矩阵、p50/p95 推理耗时。
- 关键词检索评测页：在自建的 18 条查询集上展示 Hit@1、Hit@3、MRR；可以在页面点击重新运行。

## 数据与口径（重要）

- **风险数据**：NHANES 2017–2018 公共使用文件，CDC/NCHS 官方下载；进入队列的是 18 岁以上、未标记妊娠、BMI/血压/空腹血糖/HbA1c/糖尿病问卷等关键字段完整的成人。最终完整病例 **2284 人，451 例阳性，阳性率 19.75%**。
- **结局标签**：医生诊断糖尿病（DIQ010=1）**或** HbA1c ≥ 6.5%；HbA1c 不作为特征。**空腹血糖进入模型，但不参与结局定义**。
- **模型特征**：年龄、性别、BMI、收缩压、舒张压、空腹血糖。模型没有纳入家族史、饮食、运动：2017–2018 NHANES 的 `DIQ175A` 只询问“自认有风险的人”，不是可用的全样本家族史测量。
- **限制**：NHANES 是横断面调查，模型是“当前患病/未诊断风险提示”，不能解释成未来发病风险；低/中/高阈值是验证集上初版暂定的工作值，未经临床阈值校准和外部验证；模型没有做调查权重加权分析。**不是临床筛查工具。**
- **风险模型初版测试集指标（n=343）**：AUROC 0.9211、Accuracy 0.8805、Sensitivity 0.7761、Specificity 0.9058、F1 0.7172、Brier 0.1018；单条 CPU 推理 p50 0.347 ms、p95 0.640 ms（数值以 `artifacts/risk_metrics.json` 为准）。
- **问答知识库**：首批只装入《国家基层糖尿病防治管理指南（2025）》（18 页，基本公共卫生服务项目基层糖尿病防治管理办公室、中华医学会糖尿病学分会）和《内科学（第10版）》PDF 第 755–781 页。前者面向基层医务人员管理 18 岁以上 2 型糖尿病患者，**不是普通人群个体诊断标准**；不能把教材或指南页码当作对个人的医嘱。
- **原文与授权**：原始 PDF 教材/指南只留在本地，未放入 Git 仓库。知识片段是自动抽取的，**尚未经医学专业人员逐条复核**；所有片段附 `review_status`，初始状态为“自动抽取，待医学专业复核”。
- **图谱**：初版 12 条人工整理的三元组，每条带来源和原文，存在 SQLite 中；它按问题中出现的实体参与问答展示。没有导入 DiaKG 或其他大型图谱，也没有用 LLM 自动生产图谱。
- **初版没有接入在线 LLM**：回答是原文摘录而不是生成式改写，好处是每条都能回到原文页码，坏处是不够精炼。后续可加带引用校验的 LLM 整理层。

### 已确认不能用的数据

- **Pima / `archive.ics.uci.edu/dataset/34/diabetes`**：UCI 34 现在实际是 Michael Kahn 的 AIM ’94 纵向 IDDM 数据（与本地 `Diabetes-Data` 相同），不是 Pima；Kaggle 的 `uciml/pima-indians-diabetes-database` 当前返回 404，且 UCI 已不再提供 Pima。初版没有使用它。
- **医保局 `YPSW202500255.pdf`**：实际是达格列净二甲双胍缓释片的医保申报公示材料，不是指南。
- **Diabetes 130-US Hospitals**：预测住院患者 30 天再入院，不是普通用户筛查。
- **CPubMed-KG**：当前访问返回 468，且是通用医学图谱。
- **DiaKG**：用于知识图谱的候选（22,050 实体、6,890 关系，非商业许可），需要天池提交申请审批，初版没有依赖它。
- **预防医学 PDF**：399 页只有 1 页能提取文字，是扫描件，不进入初版知识库。

## 目录结构

```text
dsh_code/
├── app/
│   ├── __init__.py          # Flask 应用工厂
│   ├── db.py                # SQLAlchemy + SQLite
│   ├── models.py            # 用户、档案、风险、方案、聊天、复核、知识库等
│   ├── auth.py / user.py / admin.py
│   ├── services/
│   │   ├── retrieval.py     # 中文 bigram BM25、来源加权、图谱关联
│   │   ├── qa.py            # 证据门槛、拒答、引用、复核日志
│   │   ├── risk.py          # 模型加载、贡献因素、阈值
│   │   └── plan.py          # 确定性饮食/运动方案
│   ├── templates/           # Jinja2 页面
│   └── static/style.css
├── scripts/
│   ├── prepare_nhanes.py    # 下载 NHANES、生成队列
│   ├── train_risk_model.py  # 训练并写模型卡/指标
│   ├── prepare_knowledge.py # 从 PDF 生成可追溯片段
│   ├── seed_demo.py         # 建库、演示账号、知识库
│   └── eval_retrieval.py    # 检索评测
├── data/processed/          # 队列、片段、图谱、评测查询（可入库）
├── artifacts/               # risk_model.joblib、risk_metrics.json
├── docs/                    # 需求基线、数据来源核查、GitHub 操作
├── thesis/                  # 论文初稿
├── tests/                   # unittest 集成测试
├── run.py
└── requirements.txt
```

## 复现训练与检索评测

```powershell
python scripts/prepare_nhanes.py      # 若已有 processed 队列，可跳过；重建需可读 XPT 的 pandas 3.0.x
python scripts/train_risk_model.py
python scripts/prepare_knowledge.py   # 需本地 PDF；仅供复现，初版已经生成片段
python scripts/eval_retrieval.py
```

NHANES 文件下载自 `https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/`；原始 XPT 保存在 `data/raw/`，不提交。

## 还没有做好的事（后续迭代）

1. 家族史、饮食、运动纳入风险模型需要另找合适数据源；当前模型没有这三类特征。
2. 低/中/高阈值要做临床校准和外部验证；当前只适合展示和比较模型。
3. 知识片段需要医学专业人员审核、校对 PDF 抽取的难字；不能用“自动抽取”冒充“已审”。
4. 问答目前是抽取式，尚未接 LLM；若接入，必须对生成文本做证据支持检查，检查不通过时不展示。
5. 暂无 HTTPS、CSRF、真正的生产级密钥/权限/审计加固；这是本地初版。

## 演示顺序（约 5 分钟）

1. 用 `demo` 登录，查看首页的档案摘要和最近一次风险评估。
2. 进入“健康档案”，修改一个指标并保存；再进入“风险预测”，点击“重新评估”，查看低/中/高风险、概率和贡献因素。
3. 点击“生成健康方案”，查看能量估算、饮食和运动建议。
4. 进入“智能问答”，先问“糖尿病患者可以吃水果吗？”，查看带 PDF 页码的原文依据；再问“二甲双胍我应该吃多少？”，查看拒绝实质回答并生成复核记录。
5. 用 `admin` 登录管理端，依次查看模型指标、检索评测、知识库片段和人工复核队列。

## 论文与提交

- 论文初稿：`thesis/基于RAG的糖尿病辅助筛查agent系统的设计与实现_初稿.docx`（41 页，目录为静态一页目录，已核对目录与正文页码；封面的姓名、学号、学院、专业、班级、指导教师字段留空，文档属性中旧作者信息已清空）。
- 论文生成脚本：学校模板不在仓库内，先设置 `THESIS_TEMPLATE` 指向本地私有模板，再运行 `scripts/build_thesis.py`，然后运行 `scripts/apply_static_toc.py`。后者依赖 `thesis/_heading_pages.json` 中记录的页码；正文增删后需要重新核对页码。
- GitHub Desktop 操作见 `docs/github-desktop.md`。

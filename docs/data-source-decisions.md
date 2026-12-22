# 数据来源核查与取舍（2026-12-22）

本文件记录的是**实际访问/读取**的结果，不是对 `数据来源.md` 的转述。核查结论以本文件为准。

## 实际可用的数据

### 风险主数据：NHANES 2017–2018（CDC/NCHS）

- 官方文件可访问：`https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/`
  - `DEMO_J.xpt` 9254 行、`GLU_J.xpt` 3036 行、`GHB_J.xpt` 6401 行、
    `BMX_J.xpt` 8704 行、`BPX_J.xpt` 8704 行、`DIQ_J.xpt` 8897 行、`PAQ_J.xpt` 5856 行。
- 关键变量：年龄、性别、`LBXGLU`/`LBDGLUSI`（空腹血糖）、`LBXGH`（HbA1c）、`BMXBMI`、`BPXSY1-4`/`BPXDI1-4`、糖尿病问卷 `DIQ010` 等。
- 初版分析队列（`data/processed/nhanes_2017_2018_risk_cohort.csv`）：
  - 全样本 9254 行；年龄≥18 岁 5856；排除妊娠标记 55；得到有效糖尿病问卷和 HbA1c 5049；关键字段完整 2284。
  - 阳性 451、阴性 1833（阳性率 19.75%）。
  - 排除了糖尿病问卷“borderline/unknown”(DIQ010=3,7,9) 及关键字段缺失。
- 初版标签：**医生诊断糖尿病(DIQ010=1) 或 HbA1c≥6.5%**。HbA1c 没有进入特征；空腹血糖是特征，没有参与结局定义。
- **重要限制**：横断面调查，只能做当前风险提示，不是未来发病预测；FPG 只测了空腹子样本，保留 `WTSAF2YR`（空腹子样本权重）、`WTMEC2YR`、PSU、strata 等列；初版尚未做加权推断与外部验证。
- 家族史：`DIQ175A` 只对“自认为有风险”的人问，18+ 仅 1070 人有记录（且编码 10=Family history），**不能当作全样本家族史变量**。初版模型没有家族史、饮食、运动特征。
- 饮食/运动问卷存在（`PAQ_J`、`DR1TOT_J` 等），初版没有将其纳入模型，避免额外预处理误差；后续可做。
- 来源页面：`GLU_J.htm`/`GHB_J.htm`/`DIQ_J.htm` 文档；CDC `NHANES Questionnaires, Datasets, and Related Documentation`。
- 官方数据使用须遵守 NCHS 的公开使用数据说明；不声称覆盖中国普通人群。

### 知识库来源（实际已读）

- **《国家基层糖尿病防治管理指南（2025）》** 18 页、文字可提取；作者：基本公共卫生服务项目基层糖尿病防治管理办公室、中华医学会糖尿病学分会；发表于《中华内科杂志》2025 年第 64 卷第 12 期，页 1169–1186。适用基层医疗卫生机构医务人员；管理人群是 18 岁及以上 2 型糖尿病患者，**不是普通人群的诊断标准**。
- **《内科学（第10版）》**：PDF 共 982 页，979 页有文字提取结果（1 页提取异常）；只取糖尿病相关章节 PDF 755–781。用于基础知识；不整本入库。需要保留“自动抽取、待医学专业复核”的状态。
- **《健康管理学 十三五(OCR)》**：373 页，有 OCR 文本；可作健康管理/生活方式辅助，初版未纳入。

## 不可用/不采用

| 来源 | 核查 | 结论 |
|---|---|---|
| Pima | 你给的 `archive.ics.uci.edu/dataset/34/diabetes` 现在是 AIM ’94 糖尿病纵向数据（Michael Kahn；1 组、20 个特征、时间序列、CC BY 4.0）。Kaggle `uciml/pima-indians-diabetes-database` 当前 404；UCI 已不再提供 Pima。 | **不能再用 Pima 做基线。** |
| 本地 `Diabetes-Data` | 70 例 IDDM 患者的血糖/胰岛素/生活方式时序数据，1994 AAAI 研讨会数据；和 UCI 34 是同一套，没有“是否患糖尿病”筛查标签。 | 不用于 U2 筛查；不是 Pima 的替代。 |
| UCI 529 Early Stage | 520 条、16 特征；来自孟加拉 Sylhet 医院问卷，主要是症状（多饮、多尿、体重下降等）及年龄、性别；CC BY 4.0。 | 辅助/以后专题；没有实验室指标，不能替代主模型。 |
| UCI 296 Diabetes 130-US | 101,766 条、47 特征；目标是住院后 30 天再入院；CC BY 4.0。 | 不是普通用户筛查，**不用**。 |
| UCI 891 CDC Diabetes Health Indicators | 253,680 条、21 个特征；目标是糖尿病或糖尿病前期自报；有高血压、BMI、吸烟、运动、蔬果，**没有空腹血糖、没有家族史**；许可证指向 CDC 原数据。 | 辅助/备用，不作主模型。 |
| 医保局附件 `YPSW202500255.pdf` | 实际内容是“2025年国家医保药品目录调整申报材料（公示版）”，药品达格列净二甲双胍缓释片，1.68MB、8 页；不是临床指南。 | **源文档里的“2024糖尿病指南在该附件中”不成立，不用。** |
| DiaKG | 天池 88836：22,050 实体、6,890 关系，18 类实体、15 类关系，来自 41 篇指南/共识；申请审批，非商业许可；`changdejie/diaKG-code` 是 Apache-2.0 代码非数据。 | 可用候选，需用户申请；初版不依赖。 |
| CPubMed-KG | 访问返回 HTTP 468；通用医学图谱，不是糖尿病专用。 | 暂不可用，不列入。 |
| GEO 糖尿病数据集 | 基因表达数据（不是临床筛查表型数据） | 不用于本系统的风险预测。 |
| MIMIC-IV | 需 PhysioNet 认证与数据使用协议。 | 初版不用，以后申请也需合规。 |
| CHARLS | 申请制，中国中老年调查。 | 以后可申请，初版不用。 |
| ADA 2025、2024 糖尿病指南 | 相关网址在自动访问时存在 403/未下载；本次没有用于初版知识库。 | 以后人工核实正式版本再使用。 |
| 《预防医学》本地 PDF | 399 页仅 1 页能提取文字，几乎全是扫描图。 | 目前不能用，先 OCR 或另找文本版。 |
| `数据来源.md` | AI 汇总的线索清单，含错误（Pima 空腹血糖、医保局附件、能否直接入库等前后矛盾）。 | 只能当搜索线索，不能当论文/系统的医学依据。 |
| `数据库.docx` | 只有浏览器标题文本，没有超链接、表、字段。 | 不是数据库设计，也不是 URL 清单。 |

## 对实施的决定

1. U2 用 NHANES 2017–2018，弃用 Pima 初版基线；把阈值、结局和限制写入模型卡。
2. 初版知识库只从 2025 指南 + 内科学选定章节生成；其他教材暂不录入。
3. 不宣称“零错误”；以证据门槛、引用与人工复核来管理不确定性。管理端能看到来源、页码、复核状态。
4. 图谱目前是 12 条人工整理且带页码的条目；DiaKG 等获批后再考虑扩充，不用无许可镜像。
5. 原 PDF、教材、授权不明文件不入 Git；论文引用按正式出处（指南、教材、NHANES 文档）标注。

## 主要链接

- NHANES 文件目录：https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/
- NHANES 文档 GLU_J：https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/GLU_J.htm
- UCI 34：https://archive.ics.uci.edu/dataset/34/diabetes
- UCI 529：https://archive.ics.uci.edu/dataset/529/early-stage-diabetes-risk-prediction
- UCI 296：https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008
- UCI 891：https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators
- DiaKG（天池）：https://tianchi.aliyun.com/dataset/88836
- CPubMed-KG：https://cpubmed.openi.org.cn/graphpage/myI

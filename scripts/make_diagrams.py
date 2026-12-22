"""Draw two simple architecture/flow diagrams for the initial thesis (Pillow)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "thesis" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"
INK = "#14352d"
MUTED = "#536e65"
GREEN = "#157a68"
LIGHT = "#e4f3ee"
BLUE = "#eaf2fb"
ORANGE = "#fff1e1"
LINE = "#b9d8cc"


def f(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def center_text(draw: ImageDraw.ImageDraw, box, text, font, fill=INK):
    x1, y1, x2, y2 = box
    lines = text.split("\n")
    heights = []
    for line in lines:
        b = draw.textbbox((0, 0), line, font=font)
        heights.append(b[3] - b[1])
    line_h = max(heights) + 8
    total = line_h * len(lines)
    y = y1 + (y2 - y1 - total) / 2
    for line in lines:
        b = draw.textbbox((0, 0), line, font=font)
        x = x1 + (x2 - x1 - (b[2] - b[0])) / 2
        draw.text((x, y), line, font=font, fill=fill)
        y += line_h


def box(draw, rect, text, fill, font, outline=LINE, radius=20, width=2):
    draw.rounded_rectangle(rect, radius=radius, fill=fill, outline=outline, width=width)
    center_text(draw, rect, text, font)


def arrow(draw, p1, p2, color=GREEN, width=4):
    draw.line([p1, p2], fill=color, width=width)
    x2, y2 = p2
    if abs(x2 - p1[0]) >= abs(y2 - p1[1]):
        direction = 1 if x2 > p1[0] else -1
        draw.polygon([(x2, y2), (x2 - 14 * direction, y2 - 8), (x2 - 14 * direction, y2 + 8)], fill=color)
    else:
        direction = 1 if y2 > p1[1] else -1
        draw.polygon([(x2, y2), (x2 - 8, y2 - 14 * direction), (x2 + 8, y2 - 14 * direction)], fill=color)


def architecture():
    W, H = 1700, 1000
    im = Image.new("RGB", (W, H), "#f7faf8")
    d = ImageDraw.Draw(im)
    d.text((60, 35), "初版系统总体架构", font=f(46, True), fill=INK)
    d.text((60, 100), "一个 SQLite 业务库；所有问答输出必须回到知识片段/图谱证据；风险模型独立于问答模型。", font=f(24), fill=MUTED)

    box(d, (60, 190, 590, 400), "普通用户端（Jinja2 页面）\n\n健康档案 · 风险预测 · 个性化方案\nRAG 问答 · 历史记录", LIGHT, f(27, True))
    box(d, (1110, 190, 1640, 400), "部署管理端（管理员权限）\n\n知识库增删改查 / 批量导入\n人工复核 · 模型/检索评测", ORANGE, f(27, True))

    box(d, (650, 180, 1050, 440), "Flask 应用层\n\n登录与角色 · 表单校验\n风险服务 · 方案规则 · 问答编排\n管理端路由", "#ffffff", f(27, True))
    arrow(d, (590, 295), (650, 295))
    arrow(d, (1050, 295), (1110, 295))

    box(d, (650, 490, 1050, 600), "风险预测服务\n标准化 Logistic Regression\n输入：年龄/性别/BMI/血压/FPG", BLUE, f(24))
    box(d, (650, 625, 1050, 735), "健康方案规则\n能量估算 + BMI/血糖/活动规则\n每条建议来源说明", BLUE, f(24))
    box(d, (650, 760, 1050, 885), "RAG 问答编排\nBM25 → 证据门槛 → 原文摘录 + 页码\n证据不足/用药/急症 → 拒答 + 复核日志", BLUE, f(23))
    arrow(d, (850, 440), (850, 490), width=3)
    arrow(d, (850, 600), (850, 625), width=3)
    arrow(d, (850, 735), (850, 760), width=3)

    box(d, (60, 470, 530, 610), "风险模型产物\nrisk_model.joblib\nrisk_metrics.json", "#ffffff", f(23))
    box(d, (60, 760, 530, 885), "知识索引与来源\n223 个片段（页码）\n12 条人工图谱关系", "#ffffff", f(23))
    arrow(d, (530, 545), (650, 545), width=3)
    arrow(d, (530, 822), (650, 822), width=3)

    box(d, (1110, 470, 1640, 600), "评测与复核\n检索 Hit@1/3、MRR\n风险 Accuracy/Recall/AUROC/耗时\nReviewCase 日志", "#ffffff", f(23))
    box(d, (1110, 760, 1640, 885), "单文件 SQLite 业务库\nusers · profiles · risk_assessments\nplans · chat_messages · reviews · kb_chunks · kg_triples", "#ffffff", f(21))
    d.text((60, 945), "说明：NHANES 横断面模型 → 当前风险提示，不是未来发病预测；初版问答为抽取式回答，未接在线 LLM。", font=f(21), fill=MUTED)
    im.save(OUT / "fig00_architecture.png")


def qa_flow():
    W, H = 1700, 420
    im = Image.new("RGB", (W, H), "#f7faf8")
    d = ImageDraw.Draw(im)
    d.text((50, 25), "RAG 问答的证据门槛与拒答流程", font=f(40, True), fill=INK)
    y1, y2 = 120, 290
    boxes = [
        ((40, y1, 280, y2), "用户问题\n（内容词、意图）", LIGHT),
        ((340, y1, 600, y2), "证据检索\nBM25 + 图谱实体", LIGHT),
        ((660, y1, 930, y2), "证据充分性判断\n分数 / 覆盖度 / 冲突", ORANGE),
        ((990, y1, 1280, y2), "抽取原文并标注页码\n[1] 《指南》PDF 第 N 页", LIGHT),
        ((1330, y1, 1660, y2), "若不足/越界/个人用药\n→ 拒答 + 管理员复核", "#fde4df"),
    ]
    for rect, text, color in boxes:
        box(d, rect, text, color, f(23, True), radius=18)
    for a, b in zip(boxes[:-1], boxes[1:]):
        arrow(d, (a[0][2], (y1 + y2) // 2), (b[0][0], (y1 + y2) // 2))
    d.text((50, 350), "初版只把检索到的原文摘录作为回答；不作无依据的生成式补全。初版评测集为自建小样本，不能代替临床正确性验证。", font=f(21), fill=MUTED)
    im.save(OUT / "fig11_qa_flow.png")


if __name__ == "__main__":
    architecture()
    qa_flow()
    print("diagrams saved to", OUT)

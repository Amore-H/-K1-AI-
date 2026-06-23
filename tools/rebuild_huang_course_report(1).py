from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "课程设计报告输出"
TARGET = OUT / "整合性课设_黄桂2315101007.docx"

FONT_CN = "宋体"
FONT_HEI = "黑体"
FONT_EN = "Times New Roman"
FONT_CODE = "Consolas"

BLUE = RGBColor(31, 77, 120)
DARK = RGBColor(0, 0, 0)
MUTED = RGBColor(90, 90, 90)
CODE_BG = "F7F9FC"
TABLE_HEAD = "E8EEF5"
TABLE_LINE = "A6A6A6"


def set_run_font(run, name=FONT_CN, size=None, bold=None, color=None, italic=None):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), name)
    if name == FONT_CN:
        rfonts.set(qn("w:ascii"), FONT_EN)
        rfonts.set(qn("w:hAnsi"), FONT_EN)
    else:
        rfonts.set(qn("w:ascii"), name)
        rfonts.set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, color=TABLE_LINE, size="6"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        tag = qn(f"w:{edge}")
        node = borders.find(tag)
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = tc_pr.find(qn("w:tcMar"))
    if mar is None:
        mar = OxmlElement("w:tcMar")
        tc_pr.append(mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def paragraph_border(p, color="D0D7DE", fill=None):
    p_pr = p._p.get_or_add_pPr()
    if fill:
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), fill)
        p_pr.append(shd)
    p_bdr = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "6")
        node.set(qn("w:space"), "2")
        node.set(qn("w:color"), color)
        p_bdr.append(node)
    p_pr.append(p_bdr)


def set_table_width(table, widths_cm):
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    total = sum(widths_cm)
    tbl_w.set(qn("w:w"), str(int(total * 567)))
    tbl_w.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_cm:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(int(width * 567)))
        grid.append(col)
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = Cm(widths_cm[idx])
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(int(widths_cm[idx] * 567)))
            tc_w.set(qn("w:type"), "dxa")


def setup_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.17)
    section.right_margin = Cm(3.17)
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)

    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN)
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(6)

    for section in doc.sections:
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("K1智能快递柜整合性课程设计报告")
        set_run_font(run, size=9, color=MUTED)
    return doc


def add_para(doc, text="", size=11, bold=False, first_line=True, align=None, after=6, before=0, color=DARK):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.25
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    if first_line:
        p.paragraph_format.first_line_indent = Cm(0.74)
    if align is not None:
        p.alignment = align
    if text:
        run = p.add_run(text)
        set_run_font(run, size=size, bold=bold, color=color)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10 if level == 2 else 6)
    p.paragraph_format.space_after = Pt(8 if level == 1 else 5)
    run = p.add_run(text)
    set_run_font(
        run,
        name=FONT_HEI,
        size=16 if level == 1 else 13 if level == 2 else 12,
        bold=True,
        color=BLUE if level <= 2 else DARK,
    )
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.35)
    p.paragraph_format.line_spacing = 1.2
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    set_run_font(run, size=11)
    return p


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(5)
    run = p.add_run(text)
    set_run_font(run, size=10, color=MUTED)
    return p


def cell_write(cell, text, bold=False, size=10.2, align=WD_ALIGN_PARAGRAPH.LEFT, color=DARK):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(text))
    set_run_font(run, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_margins(cell)
    set_cell_border(cell)


def add_table(doc, headers, rows, widths_cm=None, caption=None):
    if caption:
        add_caption(doc, caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    if widths_cm:
        set_table_width(table, widths_cm)
    for idx, head in enumerate(headers):
        cell = table.rows[0].cells[idx]
        cell_write(cell, head, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_cell_shading(cell, TABLE_HEAD)
    for row in rows:
        cells = table.add_row().cells
        for idx, item in enumerate(row):
            cell_write(cells[idx], item, align=WD_ALIGN_PARAGRAPH.CENTER if len(str(item)) <= 8 else WD_ALIGN_PARAGRAPH.LEFT)
    if widths_cm:
        set_table_width(table, widths_cm)
    add_para(doc, "", first_line=False, after=4)
    return table


PY_KEYWORDS = {
    "def", "return", "if", "else", "elif", "for", "in", "try", "except", "finally",
    "with", "as", "class", "from", "import", "True", "False", "None", "raise", "not",
    "and", "or", "while",
}
JS_KEYWORDS = {
    "const", "let", "var", "function", "async", "await", "if", "else", "return",
    "try", "catch", "finally", "true", "false", "throw", "new",
}


def code_tokens(line, lang):
    pattern = r"(#[^\n]*|//[^\n]*|\"[^\"\\]*(?:\\.[^\"\\]*)*\"|'[^'\\]*(?:\\.[^'\\]*)*'|`[^`]*`|\b[A-Za-z_][A-Za-z0-9_]*\b|\d+|\\n|.)"
    keywords = PY_KEYWORDS if lang == "python" else JS_KEYWORDS
    for token in re.findall(pattern, line):
        color = RGBColor(36, 41, 47)
        bold = False
        if token.strip().startswith("#") or token.strip().startswith("//"):
            color = RGBColor(87, 96, 106)
            italic = True
        else:
            italic = False
        if token in keywords:
            color = RGBColor(207, 34, 46)
            bold = True
        elif (token.startswith("\"") and token.endswith("\"")) or (token.startswith("'") and token.endswith("'")) or (token.startswith("`") and token.endswith("`")):
            color = RGBColor(10, 48, 105)
        elif re.fullmatch(r"\d+", token):
            color = RGBColor(5, 80, 174)
        yield token, color, bold, italic


def add_code_block(doc, code, lang="python", title=None):
    if title:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(title)
        set_run_font(run, name=FONT_HEI, size=10.2, bold=True, color=BLUE)

    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_width(table, [14.6])
    cell = table.rows[0].cells[0]
    set_cell_shading(cell, CODE_BG)
    set_cell_border(cell, color="CBD5E1", size="8")
    set_cell_margins(cell, top=120, start=160, bottom=120, end=160)
    cell.text = ""
    lines = code.strip("\n").splitlines()
    for idx, line in enumerate(lines):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(0)
        for token, color, bold, italic in code_tokens(line, lang):
            run = p.add_run(token)
            set_run_font(run, name=FONT_CODE, size=8.4, bold=bold, color=color, italic=italic)
    add_para(doc, "", first_line=False, after=3)
    return table


def add_cover(doc):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(36)
    p.paragraph_format.space_after = Pt(24)
    run = p.add_run("整合性实践专题")
    set_run_font(run, name=FONT_HEI, size=26, bold=True)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(26)
    run = p.add_run("课程设计报告")
    set_run_font(run, name=FONT_HEI, size=22, bold=True)

    rows = [
        ("设计课题:", "基于K1开发板的智能快递柜演示系统设计"),
        ("姓   名:", "黄桂"),
        ("专   业:", "集成电路设计与集成系统"),
        ("学   号:", "2315101007"),
        ("日   期:", "2026年6月"),
        ("指导教师:", "李国刚"),
        ("个人重点:", "人脸识别、快递业务逻辑编写、前端编写、前后端整合"),
    ]
    table = doc.add_table(rows=len(rows), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    set_table_width(table, [3.4, 10.7])
    for idx, (label, value) in enumerate(rows):
        cell_write(table.rows[idx].cells[0], label, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        cell_write(table.rows[idx].cells[1], value, align=WD_ALIGN_PARAGRAPH.CENTER)
        if idx == 0:
            set_cell_shading(table.rows[idx].cells[0], TABLE_HEAD)
            set_cell_shading(table.rows[idx].cells[1], TABLE_HEAD)

    add_para(doc, "", first_line=False, after=42)
    add_para(doc, "国立华侨大学信息科学与工程学院", size=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False)
    doc.add_page_break()


def add_task_book(doc):
    add_heading(doc, "课程设计任务书", 1)
    add_heading(doc, "一、任务", 2)
    add_para(doc, "设计并实现一套基于SpacemiT K1 RISC-V开发板的智能快递柜演示系统。系统需要完成快递面单识别、包裹入柜、柜格状态记录、人脸识别取件、电子门锁或模拟开门、前端展示与硬件联动等功能，形成从存件到取件的本地闭环演示。")
    add_heading(doc, "二、要求", 2)
    for item in [
        "系统应能通过OCR摄像头识别面单中的固定演示手机号，并与演示人员信息匹配。",
        "系统应根据手机号映射得到包裹大小，再结合柜格占用状态完成自动分配。",
        "系统应提供大屏调试控制台和7寸触控Kiosk界面，分别服务联调和最终演示。",
        "取件流程应支持人脸识别，识别结果需映射到手机号后查询待取包裹。",
        "涉及电机、推杆、门锁的硬件动作必须通过后端和root硬件daemon统一控制，避免前端直接触发危险动作。",
    ]:
        add_bullet(doc, item)
    add_heading(doc, "三、队员与分工", 2)
    add_table(
        doc,
        ["成员", "主要分工", "说明"],
        [
            ["张宇星", "电机运动、推杆运动、包裹OCR识别", "负责二维步进电机、推包机构、OCR存件触发与硬件入柜流程。"],
            ["黄桂", "人脸识别、快递业务逻辑、前端编写、前后端整合", "负责人脸取件、业务状态机、柜格分配、Web/API、大屏控制台和7寸Kiosk联调。"],
            ["周子浩", "协助系统联调与测试", "参与现场测试、演示流程检查和部分资料整理。"],
        ],
        widths_cm=[2.0, 4.2, 8.0],
    )
    add_heading(doc, "四、本人完成内容", 2)
    for item in [
        "完成人脸识别取件链路，将face_id固定映射到手机号和取件人姓名。",
        "编写快递业务逻辑，维护用户、柜格、包裹、事件和状态流转。",
        "实现按手机号固定包裹大小、按演示柜格池分配柜格、重复单号自动后缀等规则。",
        "编写并整合大屏控制台、7寸Kiosk和后端HTTP API，使前端操作能够驱动业务流程和硬件daemon。",
        "整理演示安全规则：大屏可关闭真实开柜动作，Kiosk按最终演示流程执行真实业务动作，S02真实门锁、其他柜格模拟开门。",
    ]:
        add_bullet(doc, item)
    doc.add_page_break()


def add_front_matter(doc):
    add_heading(doc, "摘要", 1)
    add_para(doc, "本报告围绕本人在K1智能快递柜课程设计中的实际工作展开，重点说明人脸识别取件、快递业务逻辑编写、前端页面编写以及前后端整合。系统以K1 RISC-V开发板和BianbuOS为运行平台，通过Python后端连接OCR存件、人脸取件、本地JSON状态数据库和root权限硬件daemon；前端提供大屏调试控制台与7寸触控Kiosk两套界面。本人完成了固定演示用户映射、手机号到包裹大小的规则、柜格分配策略、包裹状态流转、取件开柜逻辑、API接口和页面交互整合。经联调，系统能够完成“识别面单手机号—创建包裹—分配柜格—入柜—人脸识别—查询待取包裹—开柜取件—状态更新”的完整业务闭环。")
    add_para(doc, "关键词：K1开发板；智能快递柜；人脸识别；快递业务逻辑；Web前端；前后端整合", first_line=False, bold=True)
    doc.add_page_break()

    add_heading(doc, "目  录", 1)
    toc = [
        "一、设计的任务与要求",
        "1、课题背景",
        "2、设计要求",
        "3、本人工作范围",
        "二、系统方案及各模块",
        "1、总体架构方案",
        "2、人脸识别取件模块",
        "3、快递业务逻辑模块",
        "4、前端界面模块",
        "5、前后端与硬件整合模块",
        "三、系统逻辑总图与接口原理",
        "四、软件流程图与核心代码分析",
        "五、软件与界面测试",
        "六、系统联调",
        "七、经验体会",
        "参考文献",
        "附录代码",
    ]
    for item in toc:
        add_para(doc, item, first_line=False, after=3)
    doc.add_page_break()


def add_body(doc):
    add_heading(doc, "一、设计的任务与要求", 1)
    add_heading(doc, "1、课题背景", 2)
    add_para(doc, "校园、社区和办公场景中的快递数量持续增加，传统人工收发方式容易出现登记慢、取件排队、状态难追踪和错拿漏拿等问题。本课题以K1开发板为本地计算与控制平台，结合摄像头、OCR、人脸识别、二维龙门架、推包舵机和电子门锁，设计一套智能快递柜演示系统。")
    add_para(doc, "根据课程相关说明，同组成员可以在系统总体论述上保持一致，但个人报告必须重点展开本人分工。因此本文只在总体架构处简要说明电机和推杆等硬件协作方式，主体内容集中在人脸识别、快递业务逻辑、前端编写和前后端整合。")
    add_heading(doc, "2、设计要求", 2)
    for item in [
        "存件端能够从OCR结果中识别固定演示手机号，并映射到收件人姓名和包裹大小。",
        "业务层能够创建包裹、分配柜格、记录事件，并保证包裹只在合法状态之间流转。",
        "取件端能够通过人脸识别获得face_id，再映射手机号并打开对应柜格。",
        "前端应同时适配1920×1080大屏调试和800×480单触点Kiosk演示。",
        "涉及真实门锁、电机和推杆的动作必须可控、可关闭或由硬件daemon串行执行。",
    ]:
        add_bullet(doc, item)
    add_heading(doc, "3、本人工作范围", 2)
    add_para(doc, "本人主要负责“用户如何存取快递、系统如何记录业务状态、界面如何驱动后端动作”的软件链路，具体包括人脸识别取件接口、快递业务状态机、柜格分配策略、Web/API服务、大屏控制台、7寸Kiosk界面，以及这些模块与硬件daemon的联调。电机运动、推杆运动和OCR底层调试由组内其他成员完成，本文在接口协同部分说明调用关系。")

    add_heading(doc, "二、系统方案及各模块", 1)
    add_heading(doc, "1、总体架构方案", 2)
    add_para(doc, "系统采用分层方案：底层由root权限硬件daemon统一管理PWM、GPIO、推包舵机和门锁；中间层由业务状态模块维护用户、柜格、包裹和事件；上层由Python HTTP服务提供API，并向两个浏览器前端提供页面。这样既保持普通用户运行OpenCV和Web界面，又把危险硬件动作集中到受控进程中。")
    add_table(
        doc,
        ["层次", "主要文件", "职责"],
        [
            ["硬件控制层", "daemon/pwm_server.py", "执行goto、store、push、unlock等命令，统一管理真实硬件动作。"],
            ["硬件客户端层", "core/motor_client.py、core/locker_controller.py", "普通用户进程通过Unix socket调用硬件daemon。"],
            ["业务状态层", "core/business_state.py、data/smart_locker_state.json", "维护包裹创建、入柜、待取、已取、异常等状态。"],
            ["识别处理层", "core/face_processor.py、core/ocr_processor.py", "完成人脸检测/识别和OCR文本采集。"],
            ["界面/API层", "ui/server.py、ui/static/*", "提供HTTP API、大屏控制台和7寸Kiosk。"],
        ],
        widths_cm=[2.7, 4.7, 6.8],
        caption="表1  系统分层结构",
    )
    add_heading(doc, "2、人脸识别取件模块", 2)
    add_para(doc, "人脸识别模块使用yolov5n-face进行人脸检测，使用ArcFace MobileFaceNet提取人脸特征，并与faces目录下预存的npy特征文件进行匹配。为适应K1平台，代码优先使用SpaceMITExecutionProvider；如果NPU推理初始化失败，则回退到CPUExecutionProvider，保证演示流程仍能继续。")
    add_table(
        doc,
        ["face_id", "姓名", "手机号", "取件逻辑"],
        [
            ["zyx / 张宇星", "张宇星", "13682479740", "识别face_id后映射手机号，再查询待取包裹。"],
            ["hg / 黄桂", "黄桂", "18965432107", "识别face_id后映射手机号，再查询待取包裹。"],
            ["zzh / 周子浩", "周子浩", "18623456789", "识别face_id后映射手机号，再查询待取包裹。"],
            ["qz / quanze / 全泽", "全泽", "13128726665", "预留演示用户，使用同一取件流程。"],
        ],
        widths_cm=[3.1, 2.1, 3.0, 6.0],
        caption="表2  固定演示人脸与手机号映射",
    )
    add_para(doc, "取件不再要求用户手动输入手机号。前端点击刷脸取件后调用/api/face-pickup，后端打开人脸摄像头并识别face_id；如果face_id存在于DEMO_FACE_ID_TO_PHONE映射表中，则进入统一_pickup取件流程。这样手机号取件和人脸取件共用同一套状态校验和开柜逻辑。")
    add_heading(doc, "3、快递业务逻辑模块", 2)
    add_para(doc, "业务状态保存在data/smart_locker_state.json中，主要包括users、lockers、parcels和events。包裹的正常流转为created -> stored -> waiting_pickup -> picked_up；出现识别、分配或硬件异常时可进入exception。状态机保证只有待取包裹才能被取走，避免重复开柜和错误释放柜格。")
    add_table(
        doc,
        ["状态", "含义", "触发条件"],
        [
            ["created", "包裹记录已创建", "OCR或手动存件提交并通过字段校验。"],
            ["stored", "包裹已分配柜格", "业务层找到可用柜格并写入柜格占用。"],
            ["waiting_pickup", "等待用户取件", "入柜后作为取件查询目标。"],
            ["picked_up", "用户已取件", "手机号或人脸取件成功，柜格被释放。"],
            ["exception", "异常状态", "无可用柜格、字段错误或硬件动作失败。"],
        ],
        widths_cm=[2.5, 3.4, 8.3],
        caption="表3  包裹状态机",
    )
    add_para(doc, "为了降低OCR识别包裹大小不稳定带来的影响，/api/store不信任前端传来的size，而是以后端固定手机号表为准。13682479740和18965432107对应大件，18623456789和13128726665对应小件；大件优先分配S01、S02，小件和中件优先分配M01、M02、L01。")
    add_heading(doc, "4、前端界面模块", 2)
    add_para(doc, "前端分为大屏控制台和7寸Kiosk两套页面。大屏控制台用于开发调试，信息密度较高，能够查看包裹、柜格、事件、用户和状态统计，并提供“真实开柜动作”开关；7寸Kiosk用于最终触控演示，界面采用大按钮、页面内数字键盘和短流程，不依赖系统输入法、鼠标或双击操作。")
    add_table(
        doc,
        ["界面", "入口", "定位"],
        [
            ["大屏控制台", "http://127.0.0.1:8000/", "用于1920×1080开发调试、状态查看、OCR文本解析、用户登记和安全测试。"],
            ["7寸Kiosk", "http://127.0.0.1:8000/kiosk", "用于800×480触控终端，提供存件、取件、柜格状态和演示清空入口。"],
            ["状态API", "/api/state", "两套前端共用状态源，定时轮询刷新柜格、包裹和事件。"],
        ],
        widths_cm=[2.4, 4.5, 7.3],
        caption="表4  前端入口与定位",
    )
    add_heading(doc, "5、前后端与硬件整合模块", 2)
    add_para(doc, "后端使用Python http.server实现轻量本地HTTP API。前端所有关键动作都通过fetch调用API：/api/ocr-store用于OCR存件，/api/face-pickup用于人脸取件，/api/state用于状态同步，/api/reset-state用于清空演示状态。当动作需要真实硬件参与时，后端再通过LockerController调用MotorController，把命令交给root权限硬件daemon执行。")
    add_table(
        doc,
        ["API", "作用", "硬件关系"],
        [
            ["/api/state", "返回柜格、包裹、用户、事件和统计信息", "只读，不触发硬件。"],
            ["/api/store", "手动创建包裹，按手机号固定大小并分配柜格", "open_locker=true时触发入柜动作。"],
            ["/api/ocr-store", "调用OCR摄像头识别面单并创建包裹", "大屏可关闭硬件，Kiosk默认真实入柜。"],
            ["/api/face-pickup", "调用人脸摄像头识别用户并取件", "识别成功后打开对应柜格。"],
            ["/api/reset-state", "清空包裹、事件和柜格占用，保留用户", "不触发硬件。"],
        ],
        widths_cm=[3.2, 5.4, 5.6],
        caption="表5  主要API接口",
    )

    add_heading(doc, "三、系统逻辑总图与接口原理", 1)
    add_para(doc, "系统有两条主业务线：存件线从OCR识别或手动录入开始，经过字段解析、固定用户匹配、柜格分配和可选硬件入柜；取件线从手机号输入或人脸识别开始，经过待取包裹查询、状态更新、柜格释放和可选开门。两条业务线共用同一个本地状态数据库，因此前端能够实时展示柜格占用和待取数量。")
    add_code_block(
        doc,
        """
存件：/api/ocr-store -> OCR手机号 -> 固定用户/大小映射 -> 分配柜格
     -> 写入JSON状态 -> LockerController.store_to_locker(locker_id)

取件：/api/face-pickup -> 人脸face_id -> 手机号映射 -> 查询waiting_pickup包裹
     -> mark_picked_up释放柜格 -> LockerController.open_locker(locker_id)
""",
        lang="text",
        title="图1  存件与取件业务链路",
    )
    add_heading(doc, "四、软件流程图与核心代码分析", 1)
    add_heading(doc, "1、固定演示用户与大小映射", 2)
    add_para(doc, "固定演示映射放在config.py中。这里把课程演示人员的手机号、姓名、人脸ID和包裹大小统一收敛到后端配置，前端只负责提交用户操作，最终大小和身份均由后端确认。")
    add_code_block(
        doc,
        """
PACKAGE_SIZE_BY_PHONE = {
    "13682479740": "large",
    "18965432107": "large",
    "18623456789": "small",
    "13128726665": "small",
}

DEMO_FACE_ID_TO_PHONE = {
    face_id: phone
    for phone, item in DEMO_RECIPIENTS.items()
    for face_id in item.get("face_ids", [])
}
""",
        title="代码1  固定手机号、包裹大小与人脸ID映射",
    )
    add_heading(doc, "2、人脸识别与回退机制", 2)
    add_para(doc, "人脸模块在后台线程中加载检测模型和识别模型。若K1上的NPU推理提供器初始化失败，程序会回退到CPU推理，避免演示时因模型后端异常导致取件链路完全不可用。")
    add_code_block(
        doc,
        """
try:
    det = Detection(self.det_path, conf_thres=0.65, use_cpu=use_cpu)
    rec = Recognition(self.rec_path, self.faces_path, use_cpu=use_cpu)
except Exception:
    if use_cpu:
        raise
    print("[Face][WARN] SpaceMIT provider init failed, fallback to CPU.")
    det = Detection(self.det_path, conf_thres=0.65, use_cpu=True)
    rec = Recognition(self.rec_path, self.faces_path, use_cpu=True)
""",
        title="代码2  人脸识别模型加载与CPU回退",
    )
    add_heading(doc, "3、包裹创建、分配和状态流转", 2)
    add_para(doc, "创建包裹时，业务层先校验姓名、手机号、快递单号和大小；随后查找可用柜格，将柜格标记为occupied，并把包裹从created推进到stored和waiting_pickup。")
    add_code_block(
        doc,
        """
locker = self.find_available_locker(size)
if locker is None:
    self.transition_parcel_status(parcel_id, PARCEL_EXCEPTION, reason="没有可用柜格")
    self.save()
    raise RuntimeError("没有可用柜格")

locker["occupied"] = True
locker["door_open"] = False
locker["parcel_id"] = parcel_id
parcel["locker_id"] = locker["locker_id"]

self.transition_parcel_status(parcel_id, PARCEL_STORED)
self.transition_parcel_status(parcel_id, PARCEL_WAITING)
self.add_event("parcel_stored", {"parcel_id": parcel_id, "locker_id": locker["locker_id"]})
""",
        title="代码3  包裹入柜状态更新",
    )
    add_heading(doc, "4、人脸取件接口", 2)
    add_para(doc, "人脸取件接口只负责识别身份和转换为手机号，真正的取件操作复用_pickup。这样能够避免“手机号取件”和“人脸取件”出现两套不一致的释放柜格逻辑。")
    add_code_block(
        doc,
        """
def _face_pickup(payload: dict) -> dict:
    face_id = _capture_face_id(payload.get("timeout_s"))
    phone = _phone_from_face_id(face_id)
    if not phone:
        raise RuntimeError(f"人脸 {face_id} 未绑定手机号")

    phone, recipient = _recipient_from_phone(phone)
    result = _pickup({"phone": phone, "open_locker": payload.get("open_locker", True)})
    result["face_id"] = face_id
    result["receiver_phone"] = phone
    result["receiver_name"] = (recipient or {}).get("name", face_id)
    return result
""",
        title="代码4  /api/face-pickup核心逻辑",
    )
    add_heading(doc, "5、Kiosk前端调用", 2)
    add_para(doc, "Kiosk界面把用户动作压缩为大按钮流程。以刷脸取件为例，页面提示用户面向摄像头，随后调用/api/face-pickup；成功后刷新状态并进入结果页。")
    add_code_block(
        doc,
        """
async function pickupByFace() {
  toast('正在进行人脸识别，请面向摄像头');
  const result = await api('/api/face-pickup', { open_locker: true });
  await loadState(true);
  showResult('取件完成', result.message || '识别成功，柜门已打开');
}
""",
        lang="javascript",
        title="代码5  7寸Kiosk一键人脸取件",
    )

    add_heading(doc, "五、软件与界面测试", 1)
    add_table(
        doc,
        ["测试项", "测试方法", "结果"],
        [
            ["固定手机号解析", "向/api/parse-waybill提交含18965432107的面单文本", "返回黄桂、大件，表单可自动填充。"],
            ["柜格分配", "连续存入大件和小件包裹", "大件进入S01/S02，小件进入M01/M02/L01，未重复占用。"],
            ["人脸取件", "识别hg、zyx、zzh等face_id", "face_id映射手机号后可查询待取包裹并完成取件。"],
            ["大屏安全开关", "关闭真实开柜动作后执行存件/取件", "业务状态更新，但不触发硬件动作。"],
            ["Kiosk演示流程", "点击OCR存件、刷脸取件、清空演示状态", "流程短、按钮大，适合800×480触控屏。"],
        ],
        widths_cm=[3.0, 5.9, 5.3],
        caption="表6  本人负责模块测试记录",
    )
    add_para(doc, "测试时优先使用open_locker:false验证业务状态，确认包裹、柜格、事件均正确后，再在硬件安全条件满足时开启真实开柜动作。这样能够避免在页面和API仍未稳定时反复触发电机、门锁或推杆。")

    add_heading(doc, "六、系统联调", 1)
    add_para(doc, "联调过程中主要解决了几个问题：前端按钮只改变界面但未触发真实业务；取件最初仍需要手动手机号，不能体现人脸识别；OCR中文姓名识别不稳定；两路摄像头容易被错误占用；硬件动作需要root权限而Web界面应由普通用户运行。最终方案将存件入口改为固定手机号映射，将取件入口改为人脸识别，并把OCR摄像头默认设为22、人脸摄像头默认设为20。")
    add_para(doc, "硬件联调采用“先业务后硬件”的顺序。大屏控制台用于open_locker:false安全测试；确认业务状态正确后，再启动sudo python3 daemon/pwm_server.py，由后端通过LockerController串行调用硬件daemon。S02柜格使用GPIO50真实门锁脉冲，其余柜格在当前硬件条件下进行模拟开门。")

    add_heading(doc, "七、经验体会", 1)
    add_para(doc, "本次课程设计让我认识到，一个嵌入式演示系统是否稳定，并不只取决于某个模型识别率或某个页面是否美观，更取决于业务流程中的每一步能否被解释、被测试、被恢复。OCR识别中文姓名不稳定时，我把业务入口改为识别手机号并固定映射；只有一个真实门锁时，系统明确S02真实开锁、其他柜格模拟；硬件权限复杂时，系统把GPIO/PWM收敛到root daemon。")
    add_para(doc, "从个人分工看，我主要完成了系统的软件业务闭环：人脸识别结果如何变成取件身份，面单识别结果如何变成包裹记录，前端按钮如何变成后端状态变化，后端状态如何安全地触发硬件动作。后续如果继续完善，可以把JSON状态升级为SQLite数据库，增加更完整的异常恢复页面，并为更多柜格补充真实门锁GPIO。")


def add_refs_and_appendix(doc):
    add_heading(doc, "参考文献", 1)
    refs = [
        "[1] SpacemiT K1开发板与BianbuOS相关资料，2026。",
        "[2] OpenCV Documentation: VideoCapture and image processing interfaces.",
        "[3] ONNX Runtime Documentation: inference providers and model runtime.",
        "[4] PaddleOCR Project Documentation: OCR detection and recognition pipeline.",
        "[5] Linux Kernel Documentation: sysfs GPIO and PWM user interfaces.",
    ]
    for ref in refs:
        add_para(doc, ref, first_line=False, after=3)

    add_heading(doc, "附录代码", 1)
    add_para(doc, "附录列出本人负责模块的核心代码片段，完整源码随工程一并提交。")
    add_code_block(
        doc,
        """
def _store_parcel(payload: dict) -> dict:
    receiver_phone = normalize_phone(payload.get("receiver_phone") or "")
    receiver_phone, size = _fixed_size_from_phone(receiver_phone)
    if not size:
        raise ValueError("手机号不在固定大小表中")

    parcel = store.create_parcel(
        receiver_name=receiver_name,
        receiver_phone=receiver_phone,
        tracking_no=tracking_no,
        size=size,
        raw_ocr_text=raw_ocr_text,
    )
    if should_open and parcel.get("locker_id"):
        _store_to_locker(parcel["locker_id"])
    return {"ok": True, "parcel": _public_parcel(parcel)}
""",
        title="附录代码1  存件业务入口",
    )
    add_code_block(
        doc,
        """
async function ocrStoreParcel() {
  toast('正在 OCR 识别并入柜，请保持面单在摄像头画面中');
  const result = await api('/api/ocr-store', { open_locker: true });
  await loadState(true);
  showResult('存件完成', result.message || 'OCR 识别完成，已开始入柜动作');
}
""",
        lang="javascript",
        title="附录代码2  Kiosk OCR存件入口",
    )


def main():
    OUT.mkdir(exist_ok=True)
    doc = setup_document()
    add_cover(doc)
    add_task_book(doc)
    add_front_matter(doc)
    add_body(doc)
    add_refs_and_appendix(doc)
    doc.save(TARGET)
    print(TARGET)


if __name__ == "__main__":
    main()

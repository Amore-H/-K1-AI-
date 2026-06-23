from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "课程设计报告输出"
OUT.mkdir(exist_ok=True)

TITLE = "基于K1开发板的智能快递柜演示系统设计"
DATE_RANGE = "2026年6月"
FONT_CN = "宋体"
FONT_EN = "Times New Roman"
HEADING_FONT = "黑体"
ACCENT = RGBColor(31, 77, 120)


def set_run_font(run, name=FONT_CN, size=None, bold=None, color=None):
    run.font.name = name
    rfonts = run._element.get_or_add_rPr().get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), FONT_EN if name == FONT_CN else name)
    rfonts.set(qn("w:hAnsi"), FONT_EN if name == FONT_CN else name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def setup_doc():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.2)
    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN)
    normal.font.size = Pt(11)
    return doc


def para(doc, text="", size=11, bold=None, align=None, first_line=True, after=6):
    p = doc.add_paragraph()
    if text:
        run = p.add_run(text)
        set_run_font(run, size=size, bold=bold)
    if align is not None:
        p.alignment = align
    p.paragraph_format.line_spacing = 1.25
    p.paragraph_format.space_after = Pt(after)
    if first_line:
        p.paragraph_format.first_line_indent = Cm(0.74)
    return p


def heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(
        run,
        name=HEADING_FONT,
        size=16 if level == 1 else 13 if level == 2 else 12,
        bold=True,
        color=ACCENT if level < 3 else RGBColor(0, 0, 0),
    )
    return p


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    set_run_font(run, size=11)
    p.paragraph_format.left_indent = Cm(0.74)
    p.paragraph_format.first_line_indent = Cm(-0.35)
    p.paragraph_format.line_spacing = 1.2
    p.paragraph_format.space_after = Pt(4)
    return p


def shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def cell_text(cell, text, bold=False, size=10.2, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.line_spacing = 1.12
    run = p.add_run(str(text))
    set_run_font(run, size=size, bold=bold)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def table(doc, headers, rows):
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    for idx, item in enumerate(headers):
        cell_text(tbl.rows[0].cells[idx], item, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        shade_cell(tbl.rows[0].cells[idx], "E8EEF5")
    for row in rows:
        cells = tbl.add_row().cells
        for idx, item in enumerate(row):
            cell_text(cells[idx], item)
    para(doc, "", first_line=False, after=2)
    return tbl


def code(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.3)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text.strip())
    set_run_font(run, name="Consolas", size=8.5)
    return p


def cover(doc, person, focus):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(20)
    run = p.add_run("整合性实践专题")
    set_run_font(run, name=HEADING_FONT, size=24, bold=True)

    rows = [
        ("设计课题:", TITLE),
        ("姓   名:", person),
        ("专   业:", "待填写"),
        ("学   号:", "待填写"),
        ("日   期:", DATE_RANGE),
        ("指导教师:", "待填写"),
        ("个人重点:", focus),
    ]
    tbl = doc.add_table(rows=len(rows), cols=2)
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (label, value) in enumerate(rows):
        cell_text(tbl.rows[idx].cells[0], label, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        cell_text(tbl.rows[idx].cells[1], value)
        tbl.rows[idx].cells[0].width = Cm(3.2)
        tbl.rows[idx].cells[1].width = Cm(12)
    para(doc, "", first_line=False)
    para(doc, "国立华侨大学信息科学与工程学院", size=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, first_line=False)
    doc.add_page_break()


def task_book(doc, person, tasks):
    heading(doc, "课程设计任务书", 1)
    heading(doc, "一、任务", 2)
    para(doc, "设计并实现一套基于K1 RISC-V开发板的智能快递柜演示系统。系统能够完成快递面单识别、包裹入柜、柜格状态记录、人脸识别取件、电子门锁或模拟开门、前端展示与硬件联动等功能，形成从存件到取件的闭环演示。")
    heading(doc, "二、要求", 2)
    for item in [
        "系统应能通过摄像头和OCR模型识别面单中的手机号，并与固定演示人员信息匹配。",
        "系统应根据包裹大小和柜格占用状态分配柜格，避免重复占用同一柜格。",
        "入柜时应能控制二维龙门架移动到目标柜格坐标，随后执行推杆动作并返回原点。",
        "取件时应能通过人脸识别匹配用户，查询待取包裹，并触发对应柜格开门或模拟开门。",
        "系统应提供Web控制台和7寸触控Kiosk界面，支持演示状态查看与清空。",
    ]:
        bullet(doc, item)
    heading(doc, "三、队员与分工", 2)
    table(doc, ["成员", "主要分工", "说明"], [
        ["张宇星", "电机运动、推杆运动、包裹OCR识别", "二维步进电机PWM/方向控制、MG995连续旋转舵机推包、OCR存件触发与硬件入柜流程。"],
        ["黄桂", "人脸识别、快递业务逻辑、前端设计和前后端整合", "人脸取件、业务状态机、柜格分配、Web/API、7寸Kiosk与硬件服务联调。"],
        ["周子浩", "待补充", "本次先不生成个人报告。"],
    ])
    heading(doc, f"四、{person}本人完成内容", 2)
    for item in tasks:
        bullet(doc, item)
    doc.add_page_break()


def abstract_toc(doc, abstract, keywords, toc_items):
    heading(doc, "摘要", 1)
    para(doc, abstract)
    para(doc, "关键词：" + "；".join(keywords), first_line=False, bold=True)
    doc.add_page_break()
    heading(doc, "目  录", 1)
    for item in toc_items:
        para(doc, item, first_line=False, after=3)
    doc.add_page_break()


def common_overview(doc, personal_angle):
    heading(doc, "1．设计的任务与要求", 1)
    heading(doc, "1.1 课题背景", 2)
    para(doc, "随着校园、社区和办公场景中快递数量增加，传统人工收发方式存在登记效率低、取件排队、状态难追踪等问题。本课程设计以K1开发板为控制与计算核心，结合摄像头、OCR、人脸识别、步进电机、舵机推杆和电子门锁，完成智能快递柜的缩小版演示系统。")
    heading(doc, "1.2 总体功能指标", 2)
    for item in [
        "存件端能够从面单画面中识别11位手机号，并由固定映射确定取件人姓名和包裹大小。",
        "系统能够根据包裹大小和柜格占用状态分配柜格，大件优先进入S01、S02，小件/中件优先进入M01、M02，L01最后使用。",
        "硬件动作采用“业务服务下发柜号 -> 硬件daemon移动龙门架 -> 推杆推出并回收 -> 龙门架回原点”的顺序。",
        "取件端能够通过人脸识别得到face_id，再映射到手机号和待取包裹，S02柜格使用GPIO50真实门锁脉冲，其余柜格模拟开门。",
        "前端包括大屏调试控制台和7寸触控Kiosk，两者共用后端API和本地JSON状态数据库。",
    ]:
        bullet(doc, item)
    heading(doc, "1.3 本人设计范围", 2)
    para(doc, personal_angle)
    heading(doc, "2．系统方案及各模块", 1)
    heading(doc, "2.1 总体架构方案", 2)
    para(doc, "系统采用分层架构。底层由root权限运行的硬件daemon统一管理PWM、GPIO、舵机和门锁；中间层由业务状态模块维护用户、柜格、包裹和事件；上层由Web/API服务提供OCR存件、人脸取件、手动测试和前端页面。这样做的好处是OpenCV和Web界面可以用普通用户运行，避免sudo运行图形程序导致显示权限问题，同时把危险的GPIO/PWM操作集中在一个受控进程中。")
    table(doc, ["层次", "主要文件", "职责"], [
        ["硬件控制层", "daemon/pwm_server.py、core/gpio_actuators.py", "管理X/Y轴PWM、方向GPIO、推包舵机GPIO49、门锁GPIO50和入柜动作。"],
        ["硬件客户端层", "core/motor_client.py、core/locker_controller.py", "通过Unix socket发送goto、store、push、unlock等命令，屏蔽底层权限细节。"],
        ["业务状态层", "core/business_state.py、data/smart_locker_state.json", "维护包裹创建、入柜、待取、已取、异常状态和柜格占用。"],
        ["识别处理层", "core/ocr_processor.py、core/face_processor.py、base/*", "异步执行OCR、人脸检测与人脸特征匹配。"],
        ["界面/API层", "ui/server.py、ui/static/*", "提供大屏控制台、7寸Kiosk和HTTP API。"],
    ])
    heading(doc, "2.2 技术路线比较", 2)
    table(doc, ["方案", "特点", "优缺点", "结论"], [
        ["单一main.py直接控制硬件", "所有识别、业务、GPIO在一个进程中执行", "实现简单，但sudo运行OpenCV窗口容易出现显示权限问题，硬件动作和业务逻辑耦合严重。", "仅适合早期调试。"],
        ["Web服务直接写/sys/class/gpio", "前端请求到达后由Web进程直接操作GPIO/PWM", "接口路径短，但普通用户权限不足；若Web异常可能导致硬件状态不可控。", "不作为最终方案。"],
        ["硬件daemon + Web/API分层", "root daemon负责硬件，Web/API负责业务和界面，通过socket通信", "权限边界清晰，便于调试和联调；需要设计命令协议。", "最终采用。"],
    ])


def refs_appendix(doc, who):
    heading(doc, "参考文献", 1)
    for item in [
        "[1] SpacemiT K1开发板与BianbuOS相关资料，2026。",
        "[2] OpenCV Documentation: VideoCapture and image processing interfaces.",
        "[3] PaddleOCR Project Documentation: OCR detection and recognition pipeline.",
        "[4] ONNX Runtime Documentation: inference provider and model runtime.",
        "[5] Linux Kernel Documentation: sysfs GPIO and PWM user interfaces.",
    ]:
        para(doc, item, first_line=False, after=3)
    heading(doc, "附录代码", 1)
    para(doc, "附录列出本人负责模块的核心代码片段，完整源码随电子版工程一并提交。")
    if who == "zhang":
        code(doc, """
# daemon/pwm_server.py: 柜格级入柜动作
move = start_goto_xy({"x": target_x, "y": target_y})
wait_move_done(move)
push_resp = push_parcel_hardware()
if config.GANTRY_RETURN_HOME:
    home_move = start_goto_xy({"x": 0, "y": 0})
    wait_move_done(home_move)
""")
        code(doc, """
# core/gpio_actuators.py: 连续旋转舵机推杆
servo_push_out(gpio, center_us=1215, delta_us=500, seconds=5.8)
time.sleep(0.2)
servo_pull_back(gpio, center_us=1215, delta_us=500, seconds=5.58)
""")
    else:
        code(doc, """
# config.py: 固定演示用户和人脸映射
PACKAGE_SIZE_BY_PHONE = {
    "13682479740": "large",
    "18965432107": "large",
    "18623456789": "small",
    "13128726665": "small",
}
DEMO_FACE_ID_TO_PHONE = {face_id: phone for phone, item in DEMO_RECIPIENTS.items()
                         for face_id in item.get("face_ids", [])}
""")
        code(doc, """
# ui/static/kiosk.js: Kiosk一键人脸取件
async function pickupByFace() {
  toast('正在进行人脸识别，请面向摄像头');
  const result = await api('/api/face-pickup', { open_locker: true });
  await loadState(true);
  showResult('取件完成', result.message || '识别成功，柜门已打开');
}
""")


def finish(doc, filename):
    for section in doc.sections:
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("K1智能快递柜课程设计报告")
        set_run_font(run, size=9, color=RGBColor(100, 100, 100))
    path = OUT / filename
    doc.save(path)
    print(path)


def zhang_report():
    doc = setup_doc()
    cover(doc, "张宇星", "电机运动控制、推杆运动控制、包裹OCR识别")
    task_book(doc, "张宇星", [
        "完成二维龙门架X/Y步进电机PWM输出、方向GPIO、相对/绝对坐标运动和回原点控制。",
        "完成MG995连续旋转舵机推杆控制，经过实际调试确定推出5.8s、回收5.58s的补偿参数。",
        "完成OCR存件链路中的面单手机号识别、摄像头调用和OCR结果接入入柜动作。",
        "完成硬件调试工具命令设计，包括move、goto、home、store、push、unlock等测试入口。",
    ])
    abstract_toc(
        doc,
        "本报告围绕本人负责的智能快递柜硬件运动与OCR存件部分展开。系统以K1开发板为核心，通过Linux sysfs PWM输出驱动DM542步进电机驱动器，实现X/Y二维龙门架的坐标移动；通过GPIO49输出软件PWM控制MG995连续旋转舵机，带动齿轮推杆完成包裹推出和回收；通过OCR模型识别快递面单中的手机号，并将识别结果交给业务系统分配柜格和触发入柜动作。设计中将硬件控制封装到root权限daemon，普通业务程序通过Unix socket下发goto、store、push等命令，提升了系统安全性和联调效率。经调试，系统能够按柜格坐标移动、等待电机停止后推包，并在动作完成后回到原点，满足课程设计演示要求。",
        ["K1开发板", "步进电机", "PWM", "MG995舵机", "OCR识别", "智能快递柜"],
        [
            "1．设计的任务与要求………………………………………………………………1",
            "2．系统方案及各模块………………………………………………………………2",
            "2.1 二维龙门架运动模块…………………………………………………………3",
            "2.2 推杆舵机模块…………………………………………………………………4",
            "2.3 OCR存件识别模块……………………………………………………………5",
            "3．系统电路与硬件连接原理………………………………………………………6",
            "4．软件流程图与核心代码分析……………………………………………………7",
            "5．硬件测试…………………………………………………………………………9",
            "6．系统联调…………………………………………………………………………10",
            "7．经验体会…………………………………………………………………………11",
            "参考文献……………………………………………………………………………12",
            "附录代码……………………………………………………………………………13",
        ],
    )
    common_overview(doc, "本人主要负责系统中与“包裹能够被准确送到柜格”有关的部分，包括X/Y两轴运动控制、推杆运动控制、OCR存件识别以及这些模块与业务流程的接口。人脸识别、前端设计和完整业务状态机由组内其他成员完成，本报告仅在系统联调处说明接口关系。")
    heading(doc, "2.3 二维龙门架运动模块", 2)
    para(doc, "龙门架由X轴和Y轴两个步进电机组成，电机驱动器采用DM542共阳极接法。PUL+、DIR+接+5V，PUL-接K1 PWM输出，DIR-接K1 GPIO方向输出。由于共阳极接法下驱动器输入为低有效，程序中保留了方向反相和PWM极性配置。")
    table(doc, ["对象", "默认连接/配置", "作用"], [
        ["X轴PWM", "pwmchip1/pwm0，对应PWM7/GPIO37", "输出步进脉冲。"],
        ["Y轴PWM", "pwmchip0/pwm0，对应PWM4", "输出步进脉冲。"],
        ["X轴方向", "GPIO70", "控制X轴正反向。"],
        ["Y轴方向", "GPIO72", "控制Y轴正反向。"],
        ["运动频率", "K1_PWM_PERIOD_NS=625000，即1600Hz", "决定单位时间脉冲数量。"],
        ["运动单位", "cm", "软件坐标与柜格坐标使用厘米标定。"],
    ])
    para(doc, "运动控制采用时间换算方法：time_ms = distance_cm * axis_speed / frequency * 1000。系统维护position_cm作为软件坐标，move用于相对移动，goto用于绝对坐标移动。为了实现两轴同步，程序先分别计算X/Y轴目标距离和运行时间，再用同一个Event同时释放两个运动线程。")
    heading(doc, "2.4 推杆舵机模块", 2)
    para(doc, "推包装置采用MG995连续旋转舵机带动齿轮和推杆。实测舵机并非位置型角度舵机，而是连续旋转舵机，脉宽表示转速和方向：接近中位脉宽时停止，高于中位值向一个方向转动，低于中位值向反方向转动。经过多次扫频和实际推包测试，系统采用中心脉宽1215us，正反向偏移500us，推出5.8s，回收5.58s。回收时间略短是为了补偿机构回程误差，减少每次来回后位置漂移。")
    table(doc, ["参数", "当前值", "说明"], [
        ["SERVO_GPIO", "GPIO49", "推杆舵机控制口。"],
        ["SERVO_CENTER_US", "1215us", "实测接近停止阈值。"],
        ["SERVO_DELTA_US", "500us", "正反转速度偏移量。"],
        ["SERVO_PUSH_OUT_S", "5.8s", "推出包裹持续时间。"],
        ["SERVO_PULL_BACK_S", "5.58s", "回收推杆持续时间。"],
        ["SERVO_PERIOD_S", "0.02s", "软件PWM周期，约50Hz。"],
    ])
    para(doc, "推杆动作必须在龙门架到达目标柜格后执行。为避免推杆与电机同时动作导致包裹卡滞，daemon中的store_to_locker_hardware先调用start_goto_xy，再调用wait_move_done，确认X/Y轴完成后才执行push_parcel_hardware。")
    heading(doc, "2.5 OCR存件识别模块", 2)
    para(doc, "OCR识别使用PaddleOCR相关ONNX模型，模型文件包括ppocr3_det_fixed.onnx、ppocr_rec_fixed.onnx和rec_word_dict.txt。由于中文姓名识别在现场光照和面单角度下不稳定，最终方案只信任OCR识别出的11位手机号，再用固定映射表得到姓名和包裹大小。本人负责把OCR识别结果接入存件动作，使面单识别到手机号后能够触发柜格分配和硬件入柜。")
    table(doc, ["手机号", "姓名", "大小"], [
        ["13682479740", "张宇星", "大件"],
        ["18965432107", "黄桂", "大件"],
        ["18623456789", "周子浩", "小件"],
        ["13128726665", "全泽", "小件"],
    ])
    heading(doc, "3．系统电路总图及硬件连接原理", 1)
    para(doc, "本系统的硬件连接可概括为K1开发板输出PWM和GPIO信号，分别驱动DM542步进电机驱动器、MG995推杆舵机以及电子门锁。步进电机部分使用独立电源给驱动器供电，K1仅提供控制信号；舵机和门锁同样需要注意电源电流能力，避免直接由弱驱动口承担负载。")
    table(doc, ["模块", "输入信号", "输出/动作", "注意事项"], [
        ["X/Y步进电机", "PWM脉冲、方向GPIO", "龙门架按软件坐标移动", "DM542共阳极接法下需考虑低有效和方向反相。"],
        ["MG995推杆", "GPIO49软件PWM", "推出/回收包裹", "连续旋转舵机不是角度一一映射，需要按时间控制。"],
        ["OCR摄像头", "/dev/video22", "采集面单图像", "与人脸摄像头分离，减少设备占用冲突。"],
        ["硬件daemon", "Unix socket命令", "统一执行goto、store、push", "必须sudo运行以获得sysfs写权限。"],
    ])
    heading(doc, "4．软件流程图与核心代码分析", 1)
    heading(doc, "4.1 入柜动作流程", 2)
    para(doc, "入柜动作的核心流程如下：OCR识别手机号 -> 业务层创建包裹并分配柜格 -> LockerController发送store_to_locker命令 -> daemon读取柜格坐标 -> X/Y两轴同步goto -> 等待两轴停止 -> 推杆推出并回收 -> 龙门架回原点 -> 返回动作结果。")
    code(doc, "OCR识别手机号\\n    ↓\\n/api/ocr-store 创建包裹\\n    ↓\\nSmartLockerStore 分配柜格\\n    ↓\\nLockerController.store_to_locker(locker_id)\\n    ↓\\ndaemon: start_goto_xy -> wait_move_done -> push_parcel_hardware -> home")
    heading(doc, "4.2 两轴同步运动代码分析", 2)
    para(doc, "start_goto_xy函数的关键点是先完成所有轴的距离和时间准备，再用start_event同步启动线程，保证X/Y两轴尽可能同时运动。")
    code(doc, "def start_goto_xy(targets):\\n    signed_moves = {}\\n    for axis in (\"x\", \"y\"):\\n        if axis in targets:\\n            signed_moves[axis] = target_to_signed_move(axis, targets[axis])\\n    start_event = threading.Event()\\n    for axis, (distance, signed_distance, run_ms) in prepared.items():\\n        threading.Thread(target=run_axis_for_seconds_after_start, daemon=True).start()\\n    start_event.set()")
    heading(doc, "4.3 推杆代码分析", 2)
    para(doc, "推杆采用软件PWM循环输出。servo_push_out输出center+delta脉宽，servo_pull_back输出center-delta脉宽。动作结束后GPIO置0，使舵机停止接收控制脉冲，避免程序一启动舵机就持续转动。")
    code(doc, "def servo_push_out(gpio, center_us=1215, delta_us=500, seconds=5.0, period_s=0.02):\\n    _run_continuous_servo(gpio, pulse_us=int(center_us) + int(delta_us),\\n                          seconds=seconds, period_s=period_s)\\n\\ndef servo_pull_back(gpio, center_us=1215, delta_us=500, seconds=5.0, period_s=0.02):\\n    _run_continuous_servo(gpio, pulse_us=int(center_us) - int(delta_us),\\n                          seconds=seconds, period_s=period_s)")
    heading(doc, "5．硬件测试", 1)
    table(doc, ["测试项", "测试方法", "结果"], [
        ["X轴单独运动", "hardware_client输入move x 20、move x -20", "能够按设定方向运动并记录软件坐标。"],
        ["Y轴单独运动", "hardware_client输入move y 20、move y -20", "能够按设定方向运动，方向经调试后与软件坐标一致。"],
        ["二维goto", "输入goto 9 21、goto 33 54、home", "能够移动到柜格坐标并返回原点。"],
        ["推杆动作", "输入push或执行store S01", "推出5.8s、回收5.58s，动作较稳定。"],
        ["OCR存件", "面单对准OCR摄像头，识别手机号", "能够根据手机号创建包裹并触发入柜动作。"],
    ])
    heading(doc, "6．系统联调", 1)
    para(doc, "联调时先启动sudo python3 daemon/pwm_server.py，再启动python3 ui/server.py。前端点击存件入柜后，后端调用OCR摄像头识别手机号，写入本地业务数据库，然后通过LockerController调用硬件daemon完成移动与推包。测试过程中修正了PWM频率、方向反相、推杆回程时间、摄像头编号和root权限边界等问题。")
    para(doc, "最终演示中，硬件运动和OCR存件已经能够与前端业务闭环配合：识别到固定手机号后自动分配柜格，龙门架运动到对应坐标，推杆推出包裹，随后回到原点。")
    heading(doc, "7．经验体会", 1)
    para(doc, "本次课程设计让我认识到嵌入式项目的难点不仅在于代码能否运行，更在于硬件实际行为与理论参数之间存在差异。例如连续旋转舵机并不是角度控制，停止阈值需要实测；步进电机方向也会受接线、共阳极接法和反相配置影响。通过把硬件动作封装到daemon，并为每个动作提供独立测试命令，调试效率明显提高。后续如果继续完善，应增加可靠的限位输入、电气隔离和更精确的运动标定。")
    refs_appendix(doc, "zhang")
    finish(doc, "课程设计报告_张宇星_智能快递柜硬件运动与OCR模块.docx")


def huang_report():
    doc = setup_doc()
    cover(doc, "黄桂", "人脸识别、快递业务逻辑、前端设计、前后端整合")
    task_book(doc, "黄桂", [
        "完成人脸识别取件流程，将face_id固定映射到手机号和用户姓名。",
        "设计快递业务状态机和本地JSON数据库，维护用户、包裹、柜格和事件记录。",
        "设计柜格分配规则，按手机号确定包裹大小并避免重复占用柜格。",
        "完成Web/API服务、大屏控制台和7寸Kiosk前端，并把前端操作与后端业务和硬件daemon整合。",
        "完成演示状态清空、S02真实门锁开锁、其他柜格模拟开门等演示规则。",
    ])
    abstract_toc(
        doc,
        "本报告围绕本人负责的智能快递柜人脸取件、业务逻辑、前端设计与前后端整合部分展开。系统以K1开发板为本地运行平台，通过Web/API服务连接OCR存件、人脸识别取件、本地JSON业务数据库和硬件daemon。本人设计了固定演示用户映射、包裹状态流转、柜格分配策略、取件开柜逻辑、大屏控制台和7寸触控Kiosk界面。存件时，系统根据OCR识别出的手机号确定姓名和包裹大小并分配柜格；取件时，系统通过人脸识别得到face_id，再映射到手机号查询待取包裹，S02柜格触发GPIO50真实门锁脉冲，其余柜格进行模拟开门。经联调，系统能够完成存件、状态记录、取件、开门和演示状态重置的完整业务闭环。",
        ["智能快递柜", "人脸识别", "业务状态机", "Web前端", "前后端整合", "Kiosk"],
        [
            "1．设计的任务与要求………………………………………………………………1",
            "2．系统方案及各模块………………………………………………………………2",
            "2.1 人脸识别取件模块……………………………………………………………3",
            "2.2 快递业务状态机………………………………………………………………4",
            "2.3 前端界面设计…………………………………………………………………5",
            "2.4 前后端与硬件整合……………………………………………………………6",
            "3．系统逻辑总图与接口原理………………………………………………………7",
            "4．软件流程图与核心代码分析……………………………………………………8",
            "5．软件与界面测试…………………………………………………………………10",
            "6．系统联调…………………………………………………………………………11",
            "7．经验体会…………………………………………………………………………12",
            "参考文献……………………………………………………………………………13",
            "附录代码……………………………………………………………………………14",
        ],
    )
    common_overview(doc, "本人主要负责“用户如何存取快递、系统如何记录状态、界面如何驱动业务”的部分，包括人脸识别取件、业务状态机、柜格分配、前端页面和前后端整合。电机运动、推杆运动和OCR底层硬件联调由组内其他成员负责，本报告在接口部分说明调用关系。")
    heading(doc, "2.3 人脸识别取件模块", 2)
    para(doc, "人脸识别模块使用yolov5n-face进行人脸检测，使用ArcFace MobileFaceNet提取人脸特征，并与faces目录下预存的npy特征文件进行匹配。为了适应K1平台，代码优先使用SpaceMITExecutionProvider，若硬件推理初始化失败则回退到CPUExecutionProvider，保证演示流程不会因推理后端异常而完全中断。")
    table(doc, ["face_id", "姓名", "手机号", "取件匹配方式"], [
        ["zyx / 张宇星", "张宇星", "13682479740", "识别face_id后映射手机号，再查询待取包裹。"],
        ["hg / 黄桂", "黄桂", "18965432107", "识别face_id后映射手机号，再查询待取包裹。"],
        ["zzh / 周子浩", "周子浩", "18623456789", "识别face_id后映射手机号，再查询待取包裹。"],
        ["qz / quanze / 全泽", "全泽", "13128726665", "预留演示用户。"],
    ])
    para(doc, "取件不再要求用户手动填写手机号。前端点击“我要取件”后调用/api/face-pickup，后端打开人脸摄像头，识别到face_id后查询DEMO_FACE_ID_TO_PHONE映射表，再进入统一的_pickup取件流程。")
    heading(doc, "2.4 快递业务状态机与柜格分配", 2)
    para(doc, "业务状态保存在data/smart_locker_state.json中，包含users、lockers、parcels和events四类数据。包裹从created进入stored，再进入waiting_pickup，取件后进入picked_up；异常时可进入exception。状态机保证了取件只能针对待取包裹执行，避免重复取件或打开错误柜格。")
    table(doc, ["状态", "含义", "触发条件"], [
        ["created", "包裹记录已创建", "OCR或手动存件提交成功。"],
        ["stored", "包裹已分配柜格并执行入柜", "业务层分配柜格并可选触发硬件动作。"],
        ["waiting_pickup", "等待用户取件", "入柜完成后供取件查询。"],
        ["picked_up", "用户已取件", "手机号或人脸识别取件成功。"],
        ["exception", "异常状态", "硬件、识别或业务校验失败。"],
    ])
    para(doc, "柜格分配不再由前端任意指定大小，而是以后端固定规则为准。手机号13682479740、18965432107识别为大件，优先放入S01和S02；手机号18623456789、13128726665识别为小件，优先放入M01、M02，L01最后使用。这样可以减少OCR识别大小不稳定带来的误判。")
    heading(doc, "2.5 前端界面设计", 2)
    para(doc, "系统提供两套前端：大屏开发控制台和7寸Kiosk。大屏控制台用于调试和观察状态，包含包裹列表、柜格状态、用户登记、手动存件、OCR存件、人脸取件和硬件动作开关；7寸Kiosk用于最终拍摄演示，界面采用大按钮和页面内数字键盘，避免依赖系统输入法和鼠标。")
    table(doc, ["界面", "入口", "设计重点"], [
        ["大屏控制台", "http://127.0.0.1:8000/", "信息密度较高，便于开发者查看状态、事件和测试接口。"],
        ["7寸Kiosk", "http://127.0.0.1:8000/kiosk", "按钮大、流程短、单点触控友好，适合演示视频拍摄。"],
        ["清空演示状态", "/api/reset-state", "一键清空包裹、事件和柜格占用，但保留用户映射。"],
    ])
    para(doc, "在最终演示模式中，删除了“演示模式：不开柜”等容易误操作的开关，Kiosk默认直接执行真实业务动作。考虑到课程演示只有S02安装真实门锁，因此其他柜格开门时只显示“门锁已打开”的模拟结果。")
    heading(doc, "2.6 前后端与硬件整合", 2)
    para(doc, "Web后端使用Python http.server实现轻量API。前端所有关键动作都通过fetch调用API：/api/ocr-store用于OCR存件，/api/face-pickup用于人脸取件，/api/state用于状态同步，/api/reset-state用于清空演示状态。当动作需要硬件参与时，后端通过LockerController调用MotorController，再由Unix socket发送命令给root权限的硬件daemon。")
    table(doc, ["API", "作用", "硬件关系"], [
        ["/api/state", "返回柜格、包裹、用户、事件和统计信息", "不直接动作。"],
        ["/api/ocr-store", "打开OCR摄像头识别手机号，创建包裹并入柜", "open_locker为true时触发store_to_locker。"],
        ["/api/face-pickup", "打开人脸摄像头识别用户并取件", "识别成功后触发对应柜格开门。"],
        ["/api/reset-state", "清空演示包裹和柜格占用", "不动作。"],
        ["/api/open", "手动测试指定柜格开门", "S02触发GPIO50，其他柜格模拟。"],
    ])
    heading(doc, "3．系统逻辑总图与接口原理", 1)
    para(doc, "系统逻辑可以分为“存件”和“取件”两条主线。存件主线从OCR识别手机号开始，最终落到柜格分配和硬件入柜；取件主线从人脸识别开始，最终落到待取包裹查询和开门动作。两条主线共用同一个业务数据库，因此前端能够实时显示柜格占用和待取数量。")
    code(doc, "存件：/api/ocr-store -> OCR手机号 -> 固定用户/大小映射 -> 分配柜格 -> 写入JSON状态 -> 可选硬件入柜\\n取件：/api/face-pickup -> 人脸face_id -> 手机号映射 -> 查询waiting_pickup包裹 -> 标记picked_up -> 可选开门")
    heading(doc, "4．软件流程图与核心代码分析", 1)
    heading(doc, "4.1 OCR存件业务代码", 2)
    para(doc, "OCR存件接口先使用互斥锁防止多次同时存件，然后采集OCR文本，解析固定手机号。如未识别到快递单号，则自动生成DEMO单号，保证演示能继续。")
    code(doc, "def _ocr_store(payload):\\n    text = _capture_ocr_text(payload.get(\"timeout_s\"))\\n    parsed = _parse_waybill({\"text\": text})[\"fields\"]\\n    if not parsed.get(\"receiver_phone\"):\\n        raise RuntimeError(\"OCR 未识别到固定手机号\")\\n    if not parsed.get(\"tracking_no\"):\\n        parsed[\"tracking_no\"] = f\"DEMO{parsed['receiver_phone'][-4:]}{int(time.time())}\"\\n    return _store_parcel({...})")
    heading(doc, "4.2 人脸取件业务代码", 2)
    para(doc, "人脸取件接口将识别得到的face_id映射到手机号，然后复用统一_pickup函数，避免手机号取件和人脸取件两套逻辑不一致。")
    code(doc, "def _face_pickup(payload):\\n    face_id = _capture_face_id(payload.get(\"timeout_s\"))\\n    phone = _phone_from_face_id(face_id)\\n    if not phone:\\n        raise RuntimeError(f\"人脸 {face_id} 未绑定手机号\")\\n    result = _pickup({\"phone\": phone, \"open_locker\": payload.get(\"open_locker\", True)})\\n    result[\"face_id\"] = face_id\\n    return result")
    heading(doc, "4.3 取件状态流转代码", 2)
    para(doc, "取件时先在数据库中找出指定手机号或包裹ID对应的waiting_pickup包裹，再调用mark_picked_up释放柜格。只有状态正确的包裹才允许取件，防止已取件包裹被重复打开。")
    code(doc, "targets = [item for item in parcels\\n           if item.get(\"status\") == PARCEL_WAITING\\n           and normalize_phone(item.get(\"receiver_phone\", \"\")) == phone]\\nfor parcel in targets:\\n    picked = store.mark_picked_up(parcel[\"parcel_id\"])\\nif should_open:\\n    _open_locker(locker_id)")
    heading(doc, "5．软件与界面测试", 1)
    table(doc, ["测试项", "测试方法", "结果"], [
        ["固定手机号解析", "向/api/parse-waybill提交含18965432107的文本", "返回黄桂、大件，可进入存件流程。"],
        ["柜格分配", "连续存入大件和小件包裹", "大件进入S01/S02，小件进入M01/M02/L01，避免重复占用。"],
        ["人脸取件", "识别hg、zyx、zzh等face_id", "face_id映射手机号后可查询对应待取包裹。"],
        ["Kiosk存件", "点击存件入柜", "调用/api/ocr-store并同步柜格状态。"],
        ["演示状态清空", "点击清空演示状态", "包裹和柜格占用被清空，用户保留。"],
    ])
    heading(doc, "6．系统联调", 1)
    para(doc, "联调阶段主要解决了前端按钮只改变界面但没有触发真实硬件、取件仍要求手动手机号、OCR中文姓名识别不稳定、两路摄像头被错误占用等问题。最终将存件入口改为只识别手机号并固定匹配用户信息，将取件入口改为调用人脸识别，并把OCR摄像头设为22、人脸摄像头设为20。")
    para(doc, "在硬件联调中，前端只负责发起业务请求，硬件动作由后端通过daemon串行执行。这样既保证了界面响应和业务状态统一，也避免了多个前端请求同时抢占电机和门锁。")
    heading(doc, "7．经验体会", 1)
    para(doc, "本次课程设计让我体会到一个演示系统是否稳定，关键不只是某个模型识别率或某个页面是否美观，而是业务流程中每一步是否能被解释、被测试、被恢复。OCR识别中文姓名不稳定时，改为手机号固定映射；只有一个真实门锁时，明确S02真实开锁、其他柜格模拟；硬件权限复杂时，把GPIO/PWM收敛到daemon。通过这些取舍，系统从零散功能逐步变成可以拍摄演示的视频流程。后续可以继续完善数据库持久化、异常恢复、更多门锁GPIO和更友好的触摸屏反馈。")
    refs_appendix(doc, "huang")
    finish(doc, "课程设计报告_黄桂_智能快递柜业务逻辑与前端整合.docx")


if __name__ == "__main__":
    zhang_report()
    huang_report()

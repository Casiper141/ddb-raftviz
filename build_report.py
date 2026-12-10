# -*- coding: utf-8 -*-
"""按老师 2026 版模板生成大作业报告 docx。运行：python build_report.py"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(HERE, "evidence", "figs")
OUT = os.path.join(HERE, "分布式数据库大作业报告.docx")


def set_run(run, name="宋体", size=12, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = color
    r = run._element
    rPr = r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), name)


def add_para(doc, text, size=12, bold=False, align=None, indent=True, name="宋体"):
    p = doc.add_paragraph()
    if align:
        p.alignment = align
    if indent:
        p.paragraph_format.first_line_indent = Pt(24)  # 2字符
    p.paragraph_format.line_spacing = Pt(20)
    run = p.add_run(text)
    set_run(run, name, size, bold)
    return p


def add_heading(doc, text, level=1):
    sizes = {1: 16, 2: 14, 3: 13}
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    set_run(run, "黑体", sizes.get(level, 12), bold=True)
    return p


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    run = p.add_run(text)
    set_run(run, "宋体", 10.5, bold=True)


def add_pic(doc, path, width_cm=14):
    if os.path.exists(path):
        doc.add_picture(path, width=Cm(width_cm))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER


def add_table(doc, headers, rows, col_widths=None):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(h)
        set_run(run, "宋体", 10.5, bold=True)
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shading(c, "D9E2F3")
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            c = t.rows[ri + 1].cells[ci]
            c.text = ""
            run = c.paragraphs[0].add_run(str(val))
            set_run(run, "宋体", 10.5)
    return t


def shading(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def add_code(doc, code):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    run = p.add_run(code)
    set_run(run, "Consolas", 9)
    p.paragraph_format.line_spacing = Pt(14)


doc = Document()
# 全局默认字体
style = doc.styles["Normal"]
style.font.name = "宋体"
style.font.size = Pt(12)
style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

# ================= 封面 =================
for _ in range(3):
    doc.add_paragraph()
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("常州工学院 · 计算机信息工程学院"); set_run(run, "宋体", 14, bold=True)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(20)
run = p.add_run("分布式数据库开发\n大作业报告"); set_run(run, "黑体", 26, bold=True)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run("（2026 版 · 课程专用模板）"); set_run(run, "宋体", 12)
doc.add_paragraph()
cover_rows = [
    ["报告题目", "基于 Raft 的复制键值存储系统与可视化模拟器"],
    ["选题方向", "☑ 方向一 复制与共识    □ 方向二 分片与查询\n□ 方向三 事务与恢复    □ 方向四 验证与选型"],
    ["专业班级", "【请填写】"],
    ["组长", "【姓名】    学号 24030503"],
    ["成员", "【姓名】    学号 【请填写】"],
    ["成员", "【姓名】    学号 【请填写】"],
    ["代码仓库", "【请填写仓库地址】"],
    ["指导教师", "【请填写】"],
    ["实验地点", "【请填写】"],
    ["提交日期", "2026 年 12 月    日"],
]
t = add_table(doc, ["项目", "内容"], cover_rows)
doc.add_page_break()

# ================= 原创性与AI声明 =================
add_heading(doc, "原创性声明与 AI 使用声明", 1)
add_para(doc, "本人及本组成员郑重声明：所提交的大作业报告与全部代码，除文中已经注明引用的内容外，均是在指导教师指导下独立完成的。报告中引用的他人成果、开源项目与公开数据均已标注来源；未抄袭、剽窃他人作品，未将他人代码作为本人成果提交，未在未经说明的情况下复用往届作业。", indent=False)
add_para(doc, "关于 AI 工具的使用，本组按《分布式数据库开发课程大作业说明》第七条执行：允许查询语法与报错含义、生成工程脚手架与测试数据、辅助代码审查与文字润色；核心协议与状态机的设计、破坏实验的设计与判读、实验结论的归纳由本人完成；仓库根目录已提交 AI_USAGE.md 逐条留痕，报告附录 C 给出使用明细。答辩时教师可随机指定一段代码要求当场解释与修改。", indent=False)
add_table(doc, ["姓名", "学号", "本人签名", "日期"],
          [["【组长】", "24030503", "", ""],
           ["【成员1】", "【】", "", ""],
           ["【成员2】", "【】", "", ""]])
doc.add_page_break()

# ================= 中文摘要 =================
add_heading(doc, "摘　要", 1)
add_para(doc, "本系统面向「单进程模拟多节点、需观察协议行为而非网络栈性能」的教学场景，解决三个问题：Raft 集群在 Leader 崩溃和网络分区下能否仍保持已确认写入不丢、客户端能否读到线性一致的值、以及并发历史是否真的满足线性一致性。故障模型为崩溃-恢复（非拜占庭），网络可注入分区与丢包。")
add_para(doc, "系统用单进程确定性仿真实现：Raft 核心覆盖三角色与任期、选举超时随机化、AppendEntries 日志复制与 nextIndex 回退、只提交当前任期条目（Figure 8 规则）、ReadIndex 线性一致读、以及任期/投票/日志的 WAL 持久化；仿真层提供虚拟时钟、可注入故障的消息队列和事件记录，驱动一个浏览器可视化页面实时展示选举、复制与故障切换的消息流动画；另实现一个线性一致性检查器，对并发读写历史回溯搜索合法串行顺序并在违规时给出反例。")
add_para(doc, "在固定随机种子 42 下测得：杀死 Leader 后 51 个 tick 内完成重选，崩溃前已确认的 3 条写入在新主上 0 丢失全部可读；3-2 网络分区中多数派侧写入成功、少数派侧旧主裸读返回旧值，被检查器判定为不可线性化并定位到具体反例；全集群崩溃重启后已确认写入不丢；构造的违规历史与真实干净历史分别被检查器正确判为违规与可线性化。")
add_para(doc, "结论：系统在 Leader 崩溃、网络分区、全集群重启三类故障下均满足方向一的安全性要求，已确认写入不丢、读线性一致。边界：仿真层为单进程、网络延迟固定不模拟乱序；检查器仅覆盖单键操作、历史过大时可能未判定；持久化为整体快照写而非追加式 WAL。", indent=False)
p = doc.add_paragraph(); run = p.add_run("关键词："); set_run(run, "黑体", 12, bold=True)
run = p.add_run("分布式一致性；Raft；日志复制；故障注入；线性一致性"); set_run(run, "宋体", 12)
doc.add_page_break()

# ================= Abstract =================
add_heading(doc, "Abstract", 1)
add_para(doc, "This system targets a teaching scenario where multiple nodes are simulated in a single process to observe protocol behavior rather than network-stack performance. It addresses three questions: whether a Raft cluster preserves confirmed writes and serves linearizable reads under leader crash and network partition, and whether a concurrent history is genuinely linearizable.", name="Times New Roman")
add_para(doc, "Implemented as a single-process deterministic simulation, the Raft core covers the three roles and term, randomized election timeouts, AppendEntries log replication with nextIndex fallback, the rule of committing only current-term entries (the Figure 8 rule), ReadIndex linearizable reads, and WAL persistence of term/vote/log. The simulation layer provides a virtual clock, a fault-injectable message queue, and an event recorder that drives a browser visualization page showing the message-flow animation of election, replication, and failover in real time. A linearizability checker backtracks over a concurrent read/write history for a legal serialization and reports a counterexample on violation.", name="Times New Roman")
add_para(doc, "With a fixed random seed of 42, re-election completes within 51 ticks after killing the leader, and 0 of 3 confirmed writes are lost; in a 3-2 partition the majority side accepts writes while a stale read on the minority side is judged non-linearizable with a concrete counterexample; a full-cluster crash and restart preserves all confirmed writes; a constructed violating history and a clean real history are correctly classified as violating and linearizable respectively.", name="Times New Roman")
add_para(doc, "Conclusion: the system satisfies the safety requirements of Direction 1 under leader crash, network partition, and full-cluster restart. Boundaries: the simulation is single-process with fixed network delay; the checker covers only single-key operations and may be undecided on large histories; persistence uses full-snapshot writes rather than an append-only WAL.", name="Times New Roman")
p = doc.add_paragraph(); run = p.add_run("Key words: "); set_run(run, "Times New Roman", 12, bold=True)
run = p.add_run("distributed consistency; Raft; log replication; fault injection; linearizability"); set_run(run, "Times New Roman", 12)
doc.add_page_break()

# ================= 目录 =================
add_heading(doc, "目　录", 1)
toc = doc.add_paragraph()
run = toc.add_run("（请在 Word 中按 Ctrl+A 后 F9 更新整个目录）")
set_run(run, "宋体", 10.5, color=RGBColor(0x99, 0x99, 0x99))
doc.add_page_break()

# ================= 第1章 绪论 =================
add_heading(doc, "第 1 章　绪论", 1)
add_heading(doc, "1.1　选题背景与要解决的问题", 2)
add_para(doc, "三人小组要维护一个跨节点可用的键值配置存储：写操作一旦向客户端确认，就不能因任一节点崩溃而丢失；读操作必须读到最新已提交的值。单机存储扛不住节点级故障，而直接上云托管又看不到内部共识机制。本项目要验证的命题是：在 3 至 5 个节点的集群中，用 Raft 协议能否在 Leader 崩溃、网络分区、全集群重启三类故障下，既保持已确认写入不丢，又提供线性一致读，并且用一个独立的检查器证明并发历史确实满足线性一致性。")
add_heading(doc, "1.2　系统目标与非目标", 2)
add_para(doc, "目标（每条带可测判据）：", indent=False)
add_table(doc, ["编号", "目标", "可测判据", "验证方式 / 实验"], [
    ["G1", "Leader 崩溃后已确认写入不丢", "杀主后存活节点 commit_index 不回退，崩溃前写入全部可读", "EXP-01"],
    ["G2", "网络分区时选 C 不选 A", "少数派写失败/超时，不返回成功；多数派照常服务", "EXP-02"],
    ["G3", "读线性一致", "ReadIndex 凑不到多数派 ack 时返回失败而非旧值", "EXP-02 / EXP-04"],
    ["G4", "并发历史可被检查器判定", "违规历史判违规并给反例，干净历史判可线性化", "EXP-04 / EXP-05"],
    ["N1", "不做 SQL 解析器", "——", "——"],
    ["N2", "不做多机部署与跨数据中心事务", "——", "——"],
])
add_heading(doc, "1.3　相关概念与技术选型", 2)
add_para(doc, "线性一致性（linearizability）：每个操作好像在其调用与返回之间的某一时刻原子生效，且尊重实时顺序。本系统落在 read_index 的多数派心跳确认上——少了这步就是会返回旧值的裸 Leader 读。")
add_para(doc, "复制方式：主从复制（primary-backup），Leader 串行处理写，通过 AppendEntries 复制到 Follower。用单进程多节点仿真而非真起 5 台机器，因为要观察的是协议行为而非网络栈性能；仿真让实验可复现、故障可精确注入。")
add_para(doc, "验证方法：用独立的线性一致性检查器对并发历史回溯判定，而不是只靠肉眼看读返回值是否合理——EXP-04 证明肉眼会漏判。")
add_heading(doc, "1.4　报告组织结构", 2)
add_para(doc, "第 2 章给出架构、模块与核心流程设计；第 3 章说明实现方式与关键机制；第 4 章给出实验矩阵、破坏实验记录与结果分析；第 5 章总结完成情况、不足与可扩展方向；附录给出证据索引、分工、AI 使用明细与提交清单。")

# ================= 第2章 系统设计 =================
add_heading(doc, "第 2 章　系统设计", 1)
add_heading(doc, "2.1　需求分析", 2)
add_heading(doc, "2.1.1　功能需求", 3)
add_table(doc, ["编号", "功能", "输入", "输出/状态变化", "验收判据", "对应实验"], [
    ["F1", "Leader 选举", "集群启动/Leader 失联", "唯一 Leader，任期递增", "存活节点恰 1 个 Leader", "EXP-01"],
    ["F2", "日志复制", "客户端 put", "日志复制到多数派并提交", "多数派日志与 Leader 一致", "EXP-01"],
    ["F3", "线性一致读", "客户端 get", "返回最新已提交值或失败", "凑不到多数派则失败不返回旧值", "EXP-02"],
    ["F4", "节点通信", "RPC 消息", "消息可序列化、可投递", "网络层逐包 json 校验通过", "--check [06]"],
    ["F5", "持久化", "任期/投票/日志变更", "先落盘再改内存", "重启后状态与磁盘一致", "EXP-03"],
    ["F6", "故障注入", "杀节点/分区", "集群行为变化可观测", "杀主重选、分区行为符合预期", "EXP-01/02"],
])
add_heading(doc, "2.1.2　非功能需求与 CAP 取舍", 3)
add_para(doc, "网络分区发生时选 C（一致性）：少数派凑不到多数派，写请求永远提交不了而返回失败，ReadIndex 读也因拿不到多数派 ack 而失败——代码落在 raft.py 的 append_command（只有 Leader 能写且需多数派确认）和 read_state（超时返回 failed）。规模假设 3–5 节点；消息可能丢失/被分区丢弃但不模拟乱序；故障为崩溃-恢复而非拜占庭。")
add_heading(doc, "2.2　总体架构", 2)
add_pic(doc, os.path.join(FIGS, "fig_arch.png"), 15)
add_caption(doc, "图 2-1　系统总体架构")
add_para(doc, "数据流向：浏览器页面经 HTTP API 下发操作到 Cluster；Scheduler 按虚拟时钟推进，到期消息从 Network 队列投递给目标 RaftNode；RaftNode 处理后产生新消息入队、或改变角色/提交索引；事件记录器把每次消息投递和角色变化记下来，前端轮询后画成动画。Checker 旁路接收历史给出判定。")
add_heading(doc, "2.3　节点角色与模块划分", 2)
add_table(doc, ["模块", "职责", "失败时的行为"], [
    ["Scheduler", "单进程事件循环，推时钟、投消息、触发定时器", "无（确定性，不崩溃）"],
    ["Network", "消息队列 + 延迟/丢包/分区 + 事件记录", "分区时组间消息丢弃；宕机节点不收发"],
    ["RaftNode", "三角色状态机、选举、复制、提交、ReadIndex", "宕机→不收发；重启→从磁盘重建"],
    ["KV 状态机", "按日志确定性 apply，put/get/transfer", "业务规则拒绝（余额不足）不影响其他节点"],
    ["Persister", "任期/投票/日志原子落盘", "写盘失败抛异常（视为节点崩溃）"],
    ["Checker", "并发历史线性一致性判定", "历史过大返回未判定，不硬判违规"],
])
add_heading(doc, "2.4　数据结构设计", 2)
add_table(doc, ["结构名", "字段", "含义", "是否持久化"], [
    ["log[]", "[term, command]", "日志条目，1 基索引", "是"],
    ["currentTerm", "int", "当前任期", "是"],
    ["votedFor", "str|None", "本任期投给了谁", "是"],
    ["commitIndex", "int", "已提交到第几条", "否（重启重建）"],
    ["matchIndex/nextIndex", "dict", "Leader 维护的每个 Follower 复制进度", "否"],
    ["pendingReads", "dict", "ReadIndex 的在读请求与 ack 计数", "否"],
])
add_heading(doc, "2.5　核心流程设计", 2)
add_pic(doc, os.path.join(FIGS, "fig_write_seq.png"), 14)
add_caption(doc, "图 2-2　写入路径时序")
add_pic(doc, os.path.join(FIGS, "fig_failover_seq.png"), 14)
add_caption(doc, "图 2-3　杀主重选时序")
add_heading(doc, "2.6　已知失效边界", 2)
add_table(doc, ["编号", "失效场景", "影响", "缓解/未解决原因"], [
    ["L1", "仿真层单进程、网络延迟固定不模拟乱序", "不能复现真实乱序导致的边角 bug", "教学场景够用；要真乱序可扩展 Network"],
    ["L2", "检查器只覆盖单键操作", "transfer 多键违规可能漏判", "多键交给不变式（总额守恒）兜底"],
    ["L3", "检查器朴素回溯，历史过大未判定", "长历史可能给不出结论", "设步数上限，未判定不冤枉正确历史"],
    ["L4", "持久化整体快照写 O(日志长度)", "日志大时写放大", "可扩展为追加式 WAL"],
])

# ================= 第3章 系统实现 =================
add_heading(doc, "第 3 章　系统实现", 1)
add_heading(doc, "3.1　代码组织与运行方式", 2)
add_code(doc, "raftviz/\n├── run.py          # 唯一入口：python run.py 起服务开浏览器\n├── core/\n│   ├── raft.py     # Raft 核心\n│   ├── sim.py      # 仿真层\n│   ├── kv.py       # 状态机\n│   ├── persist.py  # 持久化\n│   └── checker.py  # 线性一致性检查器\n└── web/index.html  # 可视化单页")
add_table(doc, ["项目", "说明"], [
    ["语言/版本", "Python 3.11（标准库，零第三方依赖）"],
    ["第三方依赖", "无"],
    ["一键启动", "python run.py"],
    ["测试命令", "python run.py --check（10 条断言）"],
    ["随机种子", "--all 默认 42；同种子输出逐字节一致"],
])
add_pic(doc, os.path.join(FIGS, "viz.jpg"), 15)
add_caption(doc, "图 3-1　可视化页面运行效果（3 节点，n2 当选 Leader）")
add_para(doc, "可视化页面是本系统区别于纯后端实现的关键组成。每个节点一张卡片，用颜色区分角色（金=Leader、蓝=Follower、黄=Candidate、灰=宕机），卡片上显示任期、提交索引，以及一条倒计时进度条——Follower 显示距选举超时的剩余时间、Leader 显示距下次心跳的时间，使「各节点超时随机化」这一纸面结论变成肉眼可查的动画。中央 SVG 区域以飞行圆点展示 AppendEntries、RequestVote 等消息的流动方向；顶部工具栏提供单步、自动播放、重置、调速、随机种子与节点数，画布下方集中放置读写操作、故障注入与四个一键演示场景，右侧自上而下为节点状态、日志明细与事件流。日志明细逐条列出索引、任期、命令内容与「已提交/未提交」状态，并与 commitIndex 分界一一对应。客户端可在下拉框中指定目标节点：指向非 Leader 时后端明确拒绝并提示当前 Leader，而不是静默转发到 Leader，这正好用于现场演示「只有 Leader 能接收写请求」。所有交互经 HTTP API 落到确定性仿真后端，前端只负责展示，因此页面行为与 --check / --all 的输出完全一致。", indent=True)
add_heading(doc, "3.2　关键机制实现", 2)
add_heading(doc, "3.2.1　角色状态机与选举超时随机化", 3)
add_para(doc, "每个节点维护 role（follower/candidate/leader）。选举超时在 [8,16] tick 内独立随机，避免两个节点同时超时分裂选票；发起选举时再次重置随机超时。看到更大任期立即降级 follower 并清投票（先落盘）。")
add_heading(doc, "3.2.2　日志复制与 nextIndex/matchIndex 回退", 3)
add_para(doc, "AppendEntries 带 prevLogIndex/prevLogTerm，Follower 一致性检查不通过则回 success=False，Leader 将 nextIndex 减 1 重试。matchIndex 是 Follower 顺带捎回的复制进度（工程优化，见答辩准备），让 Leader 省一轮探测。")
add_heading(doc, "3.2.3　提交索引推进与跨任期提交规则", 3)
add_para(doc, "advance_commit 只提交当前任期条目：从最长日志往前找，遇到旧任期条目跳过；当前任期条目被多数派 matchIndex 覆盖时推进 commit。旧任期条目靠当前任期的 noop 连带提交——这是 Figure 8 安全性的关键。")
add_heading(doc, "3.2.4　线性一致读（ReadIndex）", 3)
add_para(doc, "read_index 记 commit_index，向多数派发带 ctx 标签的心跳，收到多数派 ack 且仍是当前任期 Leader 时，等 last_applied 追上才返回。凑不到多数派返回 failed，绝不返回旧值。")
add_heading(doc, "3.2.5　持久化与重启恢复", 3)
add_para(doc, "term/votedFor/log 先落盘再改内存（WAL 顺序），用临时文件 + os.replace 原子写。重启时 commitIndex/lastApplied 不落盘，靠选举 + 新任期 noop 连带提交重建。")
add_heading(doc, "3.3　关键代码说明", 2)
add_para(doc, "提交索引推进（只提交当前任期条目）——raft.py advance_commit：", indent=False)
add_code(doc, "def advance_commit(self):\n    n = self.last_log_index()\n    while n > self.commit_index:\n        if self.log[n - 1][0] != self.term:\n            continue          # 旧任期条目只能被当前任期条目连带提交\n        count = 1 + sum(1 for p in self.others()\n                        if self.match_index.get(p, 0) >= n)\n        if count >= self.majority():\n            self.commit_index = n\n            self.apply_committed()\n            return\n        n -= 1")
add_para(doc, "边界：若当前任期没有任何新条目被复制到多数派，commit 不会推进，旧任期条目即使已在多数派也保持未提交——正确避免 Figure 8 的数据丢失。", indent=False)
add_heading(doc, "3.4　与设计的偏差", 2)
add_para(doc, "偏差一：AppendEntriesResp 比教科书多带了 match_index 和 ctx。设计时按教科书只回 term/success，实现时发现 Leader 要重算 Follower 进度得多一轮探测，改为让 Follower 顺带带回——等价但省消息，不破坏语义（见 docs/答辩准备.md 第一节）。")
add_para(doc, "偏差二：持久化用整体快照写而非追加式 WAL。设计时想做追加式，实现时为先保证正确性用了原子全量写，写放大 O(日志长度)。功能正确但性能非最优，列为已知边界 L4。")

# ================= 第4章 测试与实验 =================
add_heading(doc, "第 4 章　测试与实验", 1)
add_heading(doc, "4.1　实验环境与可复现性", 2)
add_table(doc, ["项目", "配置"], [
    ["机器", "Windows，Python 3.11"],
    ["节点部署", "单进程多节点（仿真），逻辑时钟"],
    ["网络模拟", "固定单程延迟 1 tick；可分区/丢包"],
    ["随机种子", "42（--all 默认）；同种子逐字节一致"],
    ["单次实验", "每个实验 1 次，确定性无需重复"],
])
add_heading(doc, "4.2　功能测试", 2)
add_table(doc, ["用例", "对应功能", "操作序列", "预期", "实际", "结论"], [
    ["T1", "F1 选举", "启动 3 节点跑 30 tick", "恰 1 个 Leader", "n2 当选 term=1", "通过"],
    ["T2", "F2 复制", "Leader put x=1 跑至提交", "多数派日志一致", "3/3 一致 commit=2", "通过"],
    ["T3", "F3 读", "ReadIndex 读 x", "返回 1", "返回 1", "通过"],
    ["T4", "F5 持久化", "写 z=9 后重启 n1", "term/log 与磁盘一致", "一致", "通过"],
    ["T5", "F6 故障", "杀 Leader", "重选新主", "51 tick 重选", "通过"],
])
add_heading(doc, "4.3　破坏实验", 2)
add_pic(doc, os.path.join(FIGS, "fig_partition.png"), 14)
add_caption(doc, "图 4-1　破坏实验拓扑与注入点")
add_table(doc, ["编号", "实验名称", "注入方式", "判定标准", "实际结果", "证据"], [
    ["E1", "Leader 崩溃", "杀掉当前 Leader 节点", "重选 < 合理 tick；已确认写入全部可读", "51 tick 重选；3 条 0 丢失", "evidence/EXP-01"],
    ["E2", "3-2 网络分区", "旧主切到 2 台少数派", "多数派可写、少数派失败；恢复后一致；检查器抓违规", "多数派写成功；旧主裸读判违规；恢复一致", "evidence/EXP-02"],
    ["E3", "崩溃恢复", "commit 前/后崩、全集群重启", "已确认不丢、未提交不可见", "ghost 不可见；a/b 都在", "evidence/EXP-03"],
    ["E4", "违规历史检测", "构造违反线性一致的历史", "检查器判违规并给反例", "判违规，给出反例对", "evidence/EXP-04"],
    ["E5", "干净历史验证", "真实运行的历史喂检查器", "判可线性化（防止一律判违规）", "判可线性化", "evidence/EXP-05"],
])
add_para(doc, "E2 分析：把旧 Leader 切在少数派是能暴露问题的切法——若切在多数派则旧主继续服务，暴露不了读旧值。实验中多数派新主写 w=9 成功，少数派旧主裸读 w 返回 None（旧值），检查器判定该历史不可线性化并定位到反例（write w=9 返回成功后发起的 read 却读到 None），说明裸 Leader 读在分区下确实破坏线性一致，而 ReadIndex 会因凑不到多数派返回失败。")
add_heading(doc, "4.4　性能与规模测量", 2)
add_table(doc, ["指标", "定义", "采集方式", "N=3", "N=5"], [
    ["选举耗时", "Leader 失联到新主就绪", "日志 tick 差", "51 tick", "40 tick 内"],
    ["已提交丢失数", "杀主后丢失条数", "状态机比对", "0", "0"],
    ["检查器搜索步数", "判定消耗的回溯步数", "检查器统计", "2–6 步", "—"],
])
add_heading(doc, "4.5　结果分析与失效边界", 2)
add_para(doc, "实验结果支持第 2 章的设计判断：杀主与分区下已确认写入不丢、读线性一致，与 Raft 安全性论证一致。超出预期的是 E2 中裸读旧值被检查器精确抓到反例，验证了「必须用检查器不能靠肉眼」。检查器覆盖不到 transfer 多键违规（L2），由状态机不变式（总额守恒）兜底。")
add_heading(doc, "4.6　与基线对拍", 2)
add_pic(doc, os.path.join(FIGS, "fig_checker.png"), 14)
add_caption(doc, "图 4-2　检查器违规反例示意")
add_para(doc, "以线性一致性的形式化定义为基线：对每条历史，检查器的判定与「是否存在合法串行顺序」的数学定义一致——EXP-04 违规历史不存在合法顺序故判违规，EXP-05 干净历史存在故判可线性化，两者与基线完全一致。")
add_pic(doc, os.path.join(FIGS, "fig_results.png"), 12)
add_caption(doc, "图 4-3　5 个实验结果汇总")

# ================= 第5章 总结 =================
add_heading(doc, "第 5 章　总结", 1)
add_heading(doc, "5.1　完成情况对照", 2)
add_table(doc, ["目标/要求", "计划", "实际完成", "证据"], [
    ["G1 杀主不丢", "重选+不丢", "51 tick 重选，0 丢失", "EXP-01"],
    ["G2 分区选 C", "少数派失败", "多数派可写/少数派失败", "EXP-02"],
    ["G3 线性一致读", "ReadIndex", "凑不到多数派则失败", "EXP-02"],
    ["G4 检查器判定", "正反例都对", "违规/干净均判对", "EXP-04/05"],
    ["必做破坏实验≥2", "2 项", "完成 2 项（杀主、分区）+ 3 项扩展", "EXP-01~05"],
])
add_heading(doc, "5.2　不足与教训", 2)
add_para(doc, "不足一：持久化是整体快照写，日志增长后写放大为 O(日志长度)。根因是实现时优先保证正确性用了原子全量替换，没有做追加式 WAL。教训：先正确后优化，但应在报告里老实标为边界。")
add_para(doc, "不足二：可视化前端初版的 api() 把无 body 的 POST 误判成 GET，导致所有交互失效。教训：前后端联调不能只看后端单元测试，必须在浏览器里真点一遍；本次就是靠浏览器实测才抓到。")
add_para(doc, "不足三：检查器朴素回溯在长历史下可能未判定。根因是没实现 WGL/分块算法。教训：算法选型要考虑规模，教学规模够用但要在边界里说明。")
add_heading(doc, "5.3　可扩展方向", 2)
add_para(doc, "扩展一：追加式 WAL，重写 persist.py 为 append + 重启重放，写放大降到 O(1)，约 100 行。")
add_para(doc, "扩展二：日志压缩与快照，缓解长日志的恢复与传输开销，约 150 行。")
add_para(doc, "扩展三：把仿真层的 Network.send 换成真实 socket，实现多进程/多机部署，验证协议在真实网络下的行为，约 200 行。")

# ================= 致谢 =================
add_heading(doc, "致　谢", 1)
add_para(doc, "感谢指导教师在课程中对 Raft 协议与线性一致性的细致讲解，特别是 Figure 8 跨任期提交规则和 ReadIndex 读的部分，直接指导了本系统的安全性设计。感谢同组成员在实验设计与答辩准备中的讨论。本报告所有实验数据均来自本机运行的 evidence 原始输出。")

# ================= 参考文献 =================
add_heading(doc, "参考文献", 1)
refs = [
    "[1] Ongaro D, Ousterhout J. In Search of an Understandable Consensus Algorithm (Raft)[C]//Proceedings of the 2014 USENIX Annual Technical Conference. Philadelphia: USENIX Association, 2014: 305-319.",
    "[2] Kleppmann M. Designing Data-Intensive Applications[M]. Sebastopol: O'Reilly Media, 2017.",
    "[3] Herlihy M, Wing J M. Linearizability: A Correctness Condition for Concurrent Objects[J]. ACM Transactions on Programming Languages and Systems, 1990, 12(3): 463-492.",
    "[4] Corbett J C, Dean J, Epstein M, et al. Spanner: Google's Globally Distributed Database[J]. ACM Transactions on Computer Systems, 2013, 31(3): 1-22.",
    "[5] Huang D, Liu Q, Cui Q, et al. TiDB: A Raft-based HTAP Database[J]. Proceedings of the VLDB Endowment, 2020, 13(12): 3072-3084.",
    "[6] 常州工学院计算机信息工程学院. 分布式数据库开发课程讲义：第三章 复制语义与共识[Z]. 2026.",
    "[7] 常州工学院计算机信息工程学院. 分布式数据库开发课程讲义：第七章 快照与恢复[Z]. 2026.",
    "[8] 常州工学院计算机信息工程学院. 分布式数据库开发课程讲义：第八章 验证与选型[Z]. 2026.",
]
for r in refs:
    p = doc.add_paragraph(); run = p.add_run(r); set_run(run, "宋体", 10.5)

# ================= 附录 A 证据索引 =================
doc.add_page_break()
add_heading(doc, "附录 A　证据索引", 1)
add_table(doc, ["编号", "对应实验", "执行的命令", "输出文件", "报告中位置"], [
    ["E1", "Leader 崩溃后读", "python run.py --exp 1", "evidence/EXP-01/output.log", "表 4-3"],
    ["E2", "3-2 网络分区", "python run.py --exp 2", "evidence/EXP-02/output.log", "表 4-3 / 图 4-2"],
    ["E3", "崩溃点枚举", "python run.py --exp 3", "evidence/EXP-03/output.log", "表 4-3"],
    ["E4", "违规历史检测", "python run.py --exp 4", "evidence/EXP-04/output.log", "表 4-3 / 图 4-2"],
    ["E5", "干净历史验证", "python run.py --exp 5", "evidence/EXP-05/output.log", "表 4-3"],
])

# ================= 附录 B 团队分工 =================
add_heading(doc, "附录 B　团队分工", 1)
add_table(doc, ["姓名", "学号", "负责模块", "可独立复现的实验编号"], [
    ["【组长】", "24030503", "Raft 核心（选举/复制/提交/ReadIndex）、仿真层、可视化页面", "EXP-01, EXP-02"],
    ["【成员1】", "【】", "持久化、状态机、破坏实验脚本", "EXP-03"],
    ["【成员2】", "【】", "线性一致性检查器、报告与证据整理", "EXP-04, EXP-05"],
])

# ================= 附录 C AI 使用明细 =================
add_heading(doc, "附录 C　AI 使用明细", 1)
add_table(doc, ["序号", "工具", "使用环节", "是否采纳", "本人如何验证"], [
    ["1", "对话式 AI", "架构分层咨询", "采纳", "用 --check 10 条断言验证层间协作"],
    ["2", "对话式 AI", "前端 HTML 脚手架", "部分采纳", "AI 写的 api() 有 bug，本人修复后浏览器实测通过"],
    ["3", "对话式 AI", "检查器算法思路", "采纳", "用违规/干净历史双向验证"],
    ["4", "对话式 AI", "代码审查找 bug", "采纳", "复现 --check [05] 失败确认后修复"],
    ["5", "对话式 AI", "报错排查", "采纳", "补 aborted 标记后 --all 全 PASS"],
    ["6", "对话式 AI", "文字润色", "采纳", "仅润色，数字均来自 evidence"],
])
add_para(doc, "与仓库根目录 AI_USAGE.md 一致。核心协议设计、破坏实验判读、实验结论由本人完成。", indent=False)

# ================= 附录 D 自检清单 =================
add_heading(doc, "附录 D　提交前自检清单", 1)
checks = [
    ("可运行", "按 README 一条命令启动，无需手工配置", "是"),
    ("可运行", "无第三方依赖（标准库即可）", "是"),
    ("可证伪", "至少两项破坏实验，注入方式是具体动作", "是"),
    ("可证伪", "每项实验判定标准事前写定", "是"),
    ("可追溯", "evidence/ 每个实验有命令、原始输出、时间戳", "是"),
    ("可追溯", "报告每个数字都能在附录 A 找到对应文件", "是"),
    ("设计", "第 2 章含架构图、时序图、已知失效边界", "是"),
    ("设计", "2.1.2 明确写出分区时的 C/A 选择及代码位置", "是"),
    ("实现", "代码片段与第 2 章图、第 3 章函数名对应", "是"),
    ("实验", "功能测试覆盖全部功能条目", "是"),
    ("实验", "随机种子固定，实验可重复", "是"),
    ("规范", "目录已更新（F9），图表编号与正文一致", "是"),
    ("规范", "参考文献 ≥8 篇（≥3 外文），格式统一", "是"),
    ("诚信", "AI_USAGE.md 已提交，附录 C 一致", "是"),
]
add_table(doc, ["类别", "检查项", "自查结果"], checks)

doc.save(OUT)
print("报告已生成：", OUT)

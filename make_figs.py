# -*- coding: utf-8 -*-
"""生成报告用图（matplotlib，中文字体）。运行：python make_figs.py"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

FIGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", "figs")


def box(ax, x, y, w, h, text, fc="#e0f2fe", ec="#0369a1", fs=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                fc=fc, ec=ec, lw=1.5))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, x1, y1, x2, y2, color="#475569", style="-|>", lw=1.4, text="", fs=8):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style,
                                 color=color, lw=lw, mutation_scale=12))
    if text:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, text, ha="center",
                fontsize=fs, color=color)


# ---------------- 图1：系统总体架构 ----------------
def fig_arch():
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_xlim(0, 10); ax.set_ylim(0, 7); ax.axis("off")
    ax.set_title("图 2-1  系统总体架构", fontsize=13, fontweight="bold", pad=12)

    box(ax, 0.3, 5.6, 1.8, 0.9, "浏览器\n可视化页面", fc="#fef3c7", ec="#d97706")
    box(ax, 3.0, 5.6, 2.0, 0.9, "HTTP API\n(run.py)", fc="#dbeafe", ec="#2563eb")
    box(ax, 6.0, 5.6, 2.2, 0.9, "线性一致性\n检查器", fc="#fce7f3", ec="#db2777")

    # Cluster 大框
    ax.add_patch(FancyBboxPatch((0.3, 0.5), 9.4, 4.6, boxstyle="round,pad=0.03",
                                fc="#f8fafc", ec="#94a3b8", lw=1.2, ls="--"))
    ax.text(0.6, 4.85, "Cluster（单进程确定性仿真）", fontsize=10, color="#475569")

    box(ax, 0.6, 3.6, 2.6, 0.8, "Scheduler 事件循环\n(虚拟时钟)", fc="#ecfeff", ec="#0891b2")
    box(ax, 3.7, 3.6, 2.6, 0.8, "Network 消息队列\n(延迟/丢包/分区)", fc="#ecfeff", ec="#0891b2")
    box(ax, 6.8, 3.6, 2.6, 0.8, "事件记录器\n(→可视化动画)", fc="#ecfeff", ec="#0891b2")

    for i, name in enumerate(["RaftNode n1", "RaftNode n2", "RaftNode n3"]):
        x = 0.6 + i * 3.1
        box(ax, x, 1.6, 2.6, 1.5, name, fc="#dcfce7", ec="#16a34a", fs=11)
        box(ax, x + 0.15, 0.7, 2.3, 0.7, "raft 协议 + KV 状态机\n+ Persister 持久化", fc="#f0fdf4", ec="#86efac", fs=8)

    box(ax, 0.3, -0.1, 9.4, 0.0, "")  # spacer
    # 数据流箭头
    arrow(ax, 2.1, 5.6, 3.0, 6.05, text="GET/POST")
    arrow(ax, 5.0, 5.6, 6.0, 6.05, text="历史")
    arrow(ax, 4.0, 5.6, 4.0, 4.45, text="操作")
    arrow(ax, 4.0, 3.6, 1.9, 3.6, text="调度")
    arrow(ax, 1.9, 2.4, 1.9, 3.6)
    arrow(ax, 5.0, 2.4, 5.0, 3.6)
    arrow(ax, 8.1, 2.4, 8.1, 3.6)
    arrow(ax, 3.2, 2.35, 6.8, 2.35, text="AppendEntries / RequestVote", color="#a855f7")
    ax.text(5, 0.2, "持久化：每个节点一份 JSON（term / votedFor / log），原子写",
            ha="center", fontsize=9, color="#64748b")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_arch.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------- 时序图通用 ----------------
def _seq(ax, xs, labels, title, y_top=10):
    ax.set_xlim(0, 10); ax.set_ylim(0, y_top); ax.axis("off")
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    for i, (x, lab) in enumerate(zip(xs, labels)):
        ax.text(x, y_top - 0.3, lab, ha="center", fontsize=10, fontweight="bold")
        ax.plot([x, x], [0.3, y_top - 0.6], color="#94a3b8", lw=1)
    return y_top - 0.8


def _msg(ax, x1, x2, y, text, color="#0369a1", dashed=False):
    ls = (0, (4, 3)) if dashed else "-"
    ax.annotate("", xy=(x2, y), xytext=(x1, y),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4, ls=ls))
    mid = (x1 + x2) / 2
    ax.text(mid, y + 0.15, text, ha="center", fontsize=8.5, color=color)


# ---------------- 图2：写入路径时序 ----------------
def fig_write_seq():
    fig, ax = plt.subplots(figsize=(9, 6))
    xs = [1.5, 4, 6.5, 9]
    labs = ["Client", "Leader n2", "Follower n1", "Follower n3"]
    y = _seq(ax, xs, labs, "图 2-2  写入路径时序（put 复制 + 提交）")
    steps = [
        (1.5, 4, "put(k=v)"),
        (4, 6.5, "AppendEntries"), (4, 9, "AppendEntries"),
        (6.5, 4, "Resp success"), (9, 4, "Resp success"),
        (4, 4, "commit++ (多数派)"),
        (4, 4, "apply 到状态机"),
        (4, 1.5, "ok"),
    ]
    yy = y
    for x1, x2, t in steps:
        if x1 == x2:
            ax.text(x1, yy, "  " + t, fontsize=8.5, color="#16a34a")
            ax.plot([x1 - 0.2, x1 + 0.2], [yy, yy], color="#16a34a", lw=2)
        else:
            _msg(ax, x1, x2, yy, t)
        yy -= 0.75
    ax.text(5, 0.2, "Leader 收到多数派 Resp 后推进 commit_index，再 apply 到状态机，最后 ack 客户端",
            ha="center", fontsize=9, color="#64748b")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_write_seq.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------- 图3：故障切换时序 ----------------
def fig_failover_seq():
    fig, ax = plt.subplots(figsize=(9, 6))
    xs = [1.5, 4.5, 7.5]
    labs = ["Leader n2 (旧)", "Follower n1", "Follower n3"]
    y = _seq(ax, xs, labs, "图 2-3  杀主重选时序（崩溃 → 超时 → 选举）")
    ev = [
        ("× n2 崩溃", 4.5),
        ("选举超时", 7.5),
        ("n3 → Candidate, term++", 7.5),
        ("RequestVote", (7.5, 4.5)),
        ("投票", (4.5, 7.5)),
        ("n3 当选 Leader", 7.5),
        ("心跳 AppendEntries", (7.5, 4.5)),
        ("继续服务，已提交不丢", 7.5),
    ]
    yy = y
    for t, target in ev:
        if isinstance(target, tuple):
            _msg(ax, target[0], target[1], yy, t, color="#dc2626" if "Vote" in t else "#0369a1")
        else:
            col = "#dc2626" if "崩溃" in t or "超时" in t else "#16a34a"
            ax.text(target, yy, t, ha="center", fontsize=9, color=col, fontweight="bold")
        yy -= 0.75
    ax.text(4.5, 0.2, "崩溃前已确认的写入落在多数派磁盘上 → 新主上任后不丢",
            ha="center", fontsize=9, color="#64748b")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_failover_seq.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------- 图4：破坏实验拓扑 ----------------
def fig_partition():
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.set_xlim(0, 10); ax.set_ylim(0, 5); ax.axis("off")
    ax.set_title("图 4-1  破坏实验拓扑：3-2 网络分区（旧主切在少数派）", fontsize=12, fontweight="bold", pad=10)
    minority = [("n4 旧主", 1.5), ("n1", 3.2)]
    majority = [("n2", 6.0), ("n3", 7.7), ("n5 新主", 9.4)]
    for name, x in minority:
        box(ax, x - 0.7, 2.5, 1.4, 1.0, name, fc="#fee2e2", ec="#dc2626")
    for name, x in majority:
        fc = "#fef3c7" if "新主" in name else "#dbeafe"
        ec = "#d97706" if "新主" in name else "#2563eb"
        box(ax, x - 0.7, 2.5, 1.4, 1.0, name, fc=fc, ec=ec)
    ax.add_patch(FancyArrowPatch((5, 1), (5, 4.2), arrowstyle="-",
                                 color="#dc2626", lw=2, ls=(0, (6, 4))))
    ax.text(5, 4.4, "网络分区（组间消息全部丢弃）", ha="center", fontsize=9, color="#dc2626")
    ax.text(2.3, 1.3, "少数派 (2台)：凑不到多数派\n写失败 / 裸读到旧值", ha="center", fontsize=9, color="#991b1b")
    ax.text(7.7, 1.3, "多数派 (3台)：选出新主\n照常可写、线性一致读", ha="center", fontsize=9, color="#166534")
    ax.annotate("", xy=(3.2, 3.0), xytext=(1.5, 3.0),
                arrowprops=dict(arrowstyle="-|>", color="#0369a1", lw=1.4))
    ax.text(2.3, 3.2, "心跳", ha="center", fontsize=8, color="#0369a1")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_partition.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------- 图5：检查器违规反例 ----------------
def fig_checker():
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.set_xlim(0, 10); ax.set_ylim(0, 5); ax.axis("off")
    ax.set_title("图 4-2  线性一致性检查器：违规历史的反例", fontsize=12, fontweight="bold", pad=10)
    # 时间轴
    ax.plot([1, 9], [2.5, 2.5], color="#94a3b8", lw=1.5)
    ax.text(0.5, 2.5, "t", va="center", fontsize=11)
    # 操作区间
    ax.annotate("", xy=(3.2, 2.5), xytext=(1.5, 2.5),
                arrowprops=dict(arrowstyle="-", color="#a855f7", lw=3))
    ax.text(2.3, 2.9, "c2 write(x)=2  [4,5]", ha="center", fontsize=9, color="#a855f7")
    ax.annotate("", xy=(8.5, 2.5), xytext=(7.0, 2.5),
                arrowprops=dict(arrowstyle="-", color="#06b6d4", lw=3))
    ax.text(7.7, 2.9, "c1 read(x)=1  [8,9]", ha="center", fontsize=9, color="#06b6d4")
    # 实时顺序箭头
    ax.annotate("", xy=(7.0, 2.0), xytext=(3.2, 2.0),
                arrowprops=dict(arrowstyle="-|>", color="#dc2626", lw=2))
    ax.text(5.1, 1.7, "实时顺序：write 先返回，read 后发起 → write 必须排在 read 前",
            ha="center", fontsize=9, color="#dc2626")
    ax.text(5, 0.8, "矛盾：read 必须读到 2（最近的写），却读到 1 → 不存在合法串行顺序 → 不可线性化",
            ha="center", fontsize=10, color="#991b1b", fontweight="bold",
            bbox=dict(boxstyle="round", fc="#fee2e2", ec="#dc2626"))
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_checker.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


# ---------------- 图6：实验结果汇总 ----------------
def fig_results():
    fig, ax = plt.subplots(figsize=(8, 4))
    exps = ["EXP-01\n杀主重选", "EXP-02\n3-2分区", "EXP-03\n崩溃恢复", "EXP-04\n违规检测", "EXP-05\n干净历史"]
    vals = [1, 1, 1, 1, 1]
    colors = ["#10b981"] * 5
    ax.bar(exps, vals, color=colors, edgecolor="#065f46")
    ax.set_ylim(0, 1.3); ax.set_ylabel("是否通过")
    ax.set_title("图 4-3  5 个破坏/验证实验结果（seed=42，全部 PASS）", fontsize=12, fontweight="bold")
    ax.set_yticks([0, 1]); ax.set_yticklabels(["FAIL", "PASS"])
    for i, (e, v) in enumerate(zip(exps, vals)):
        ax.text(i, v + 0.05, "PASS", ha="center", fontsize=10, color="#065f46", fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "fig_results.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    fig_arch()
    fig_write_seq()
    fig_failover_seq()
    fig_partition()
    fig_checker()
    fig_results()
    print("生成图：", sorted(os.listdir(FIGS)))

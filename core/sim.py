# -*- coding: utf-8 -*-
"""
sim.py · 确定性仿真层（虚拟时钟 + 消息队列 + 故障注入 + 事件记录）
=====================================================================
对应课件第三章：状态机复制必须确定性 → 这里所有随机性都来自种子，
同一种子 = 同一条执行轨迹，实验可复现、不 flaky。

为什么不用多线程 + time.sleep？
  多线程会让"跑 20 次挂 2 次"，评分上等于跑不通。单进程事件循环
  （while 推时钟 → 取到期消息 → 交给节点 → 检查定时器）把整个系统
  变成一个纯函数：给定种子，输出唯一。FoundationDB 就是这套思路。

事件记录（给可视化页面用）：
  每条消息投递、每个角色变化、每次提交都会记一条事件，前端轮询时
  拿到新事件，就能在页面上画出"消息从 A 飞到 B"的动画。
"""

import json


def _summary(msg):
    """给可视化用的消息摘要：让人一眼看出「这条消息带了什么」。"""
    k = msg.get("kind")
    if k == "RequestVote":
        return "任期=%s 我的日志=%s@T%s" % (msg["term"], msg["last_log_index"], msg["last_log_term"])
    if k == "RequestVoteResp":
        return "任期=%s %s" % (msg["term"], "同意" if msg["vote_granted"] else "拒绝")
    if k == "AppendEntries":
        n = len(msg.get("entries") or [])
        tail = ""
        if n:
            tail = " 新条目=" + ",".join("%s@T%s" % (c.get("key", c.get("op")), t)
                                         for t, c in msg["entries"])
        return "任期=%s 前序=%s@T%s 携带%d条 对方commit=%s%s" % (
            msg["term"], msg["prev_log_index"], msg["prev_log_term"], n,
            msg["leader_commit"], tail)
    if k == "AppendEntriesResp":
        return "任期=%s %s 已复制到=%s" % (msg["term"], "成功" if msg["success"] else "失败",
                                     msg["match_index"])
    return ""


class Network:
    """不靠谱的网络：可延迟、可丢、可分区。消息进队列而不是直接投递。"""

    def __init__(self, delay=1, validate=True):
        self.delay = delay          # 固定单程延迟（tick）。固定 → 确定
        self.t = 0                  # 虚拟时钟（整数 tick）
        self._q = []                # [(到达时刻, 发送序号, 源, 目标, 消息)]
        self._seq = 0               # 全局发送序号：同刻到达时用它排序 → 确定
        self.dead = set()           # 宕机节点：消息进不来也出不去
        self._parts = []            # [(A组, B组)]，组间消息被吞掉
        self.validate = validate    # 每条消息都过 json.dumps，保证可序列化
        # 统计
        self.sent = 0
        self.dropped = 0
        self.delivered = 0
        # 事件流：给可视化用。每条 {"t", "kind", ...}
        self.events = []

    # ---------- 故障注入 ----------
    def partition(self, a, b):
        """a 组和 b 组之间的消息全部丢弃（组内照常）"""
        self._parts.append((set(a), set(b)))
        self.events.append({"t": self.t, "kind": "partition",
                            "a": sorted(a), "b": sorted(b)})

    def heal(self):
        self._parts = []
        self.events.append({"t": self.t, "kind": "heal"})

    def crash(self, nid):
        self.dead.add(nid)
        self.events.append({"t": self.t, "kind": "crash", "node": nid})

    def recover(self, nid):
        self.dead.discard(nid)
        self.events.append({"t": self.t, "kind": "recover", "node": nid})

    def _blocked(self, src, dst):
        for a, b in self._parts:
            if (src in a and dst in b) or (src in b and dst in a):
                return True
        return False

    # ---------- 收发 ----------
    def send(self, src, dst, msg):
        """投递一条消息。返回 True 表示进了队列（不代表对方收到）。"""
        self.sent += 1
        if self.validate:
            json.dumps(msg)         # 序列化不过就当场炸 —— 满足"消息可序列化"
        if src in self.dead or dst in self.dead or self._blocked(src, dst):
            self.dropped += 1
            self.events.append({"t": self.t, "kind": "drop",
                                "src": src, "dst": dst, "msg": msg.get("kind"),
                                "detail": _summary(msg)})
            return False
        self._q.append((self.t + self.delay, self._seq, src, dst, msg))
        self._seq += 1
        self.events.append({"t": self.t, "kind": "send",
                            "src": src, "dst": dst, "msg": msg.get("kind"),
                            "detail": _summary(msg), "arrive": self.t + self.delay})
        return True

    def inflight(self):
        """还没送达的消息（给可视化画「在路上」的箭头，解决"单步后不知道何时返回"）"""
        return [{"src": s, "dst": d, "msg": m.get("kind"),
                 "detail": _summary(m), "arrive": at}
                for at, _seq, s, d, m in self._q
                if s not in self.dead and d not in self.dead]

    def due(self):
        """取出所有 at <= 当前时刻 的消息，按 (到达时刻, 发送序号) 排序 → 确定"""
        hit = [m for m in self._q if m[0] <= self.t]
        if not hit:
            return []
        self._q = [m for m in self._q if m[0] > self.t]
        hit.sort(key=lambda m: (m[0], m[1]))
        self.delivered += len(hit)
        for _at, _seq, src, dst, msg in hit:
            self.events.append({"t": self.t, "kind": "recv",
                                "src": src, "dst": dst, "msg": msg.get("kind"),
                                "detail": _summary(msg)})
        return hit

    def snapshot_events(self, since=-1):
        """返回 since 之后的新事件（严格大于，避免同一 tick 的事件被重复绘制）"""
        return [e for e in self.events if e["t"] > since]


class Scheduler:
    """单进程事件循环：一个 step = 推进一个虚拟时钟。"""

    def __init__(self, net, nodes, order):
        self.net = net
        self.nodes = nodes          # {nid: node}
        self.order = list(order)    # 固定遍历顺序 → 确定
        self.steps = 0

    def step(self):
        now = self.net.t
        # ① 投递到期消息（同一刻按发送序号排，先后不靠运气）
        for _at, _seq, src, dst, msg in self.net.due():
            if dst in self.net.dead:
                continue
            node = self.nodes.get(dst)
            if node is not None:
                node.handle(src, msg, now)
        # ② 每个存活节点检查一次自己的定时器（心跳 / 选举超时）
        for nid in self.order:
            if nid in self.net.dead:
                continue
            node = self.nodes.get(nid)
            if node is not None:
                node.tick(now)
        self.net.t = now + 1
        self.steps += 1

    def run_for(self, ticks):
        for _ in range(int(ticks)):
            self.step()

    def run_until(self, pred, max_ticks=300):
        """推进到 pred() 为真，返回用掉的 tick 数；超时也返回（调用方自己判）"""
        used = 0
        while used <= max_ticks:
            if pred():
                return used
            self.step()
            used += 1
        return used

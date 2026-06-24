"""
机械臂动作封装类
基于 pymycobot 280 Socket 连接
10.219.83.239
"""

import time
from pymycobot import MyCobot280Socket


class RobotArm:
    """myCobot 280 机械臂动作封装"""

    def __init__(self, ip: str = "xxx.xxx.xxx.xxx", port: int = 9000):
        self.ip = ip
        self.port = port
        self.mc: MyCobot280Socket | None = None

    def connect(self):
        """连接机械臂"""
        print(f"[连接] 正在连接机械臂 {self.ip}:{self.port} ...")
        self.mc = MyCobot280Socket(self.ip, self.port)
        print("[连接] 连接成功 ✓")

    def disconnect(self):
        """断开连接（释放舵机）"""
        if self.mc:
            print("[断开] 已释放所有舵机")
            self.mc = None

    # ── 基础动作 ──────────────────────────────────────

    def reset(self, speed: int = 50):
        """归零：所有关节回到 0°"""
        print("[动作] 归零复位...")
        self.mc.send_angles([0, 0, 0, 0, 0, 0], speed)
        time.sleep(2)
        print("[动作] 归零完成 ✓")

    def rest_pose(self, speed: int = 50):
        """待机姿态：折叠收起"""
        print("[动作] 进入待机姿态...")
        self.mc.send_angles([0, -120, 120, -90, 0, 0], speed)
        time.sleep(2)
        print("[动作] 待机姿态完成 ✓")

    def observe_pose(self, speed: int = 50):
        """观测姿态：直立前倾"""
        print("[动作] 进入观测姿态...")
        self.mc.send_angles([0, -45, 90, -45, 0, 0], speed)
        time.sleep(2)
        print("[动作] 观测姿态完成 ✓")

    # ── 摇摆动作 ──────────────────────────────────────

    def shake_joint(self, joint_id: int, angle: float = 50,
                    rounds: int = 3, speed: int = 50):
        """指定关节左右摇摆"""
        print(f"[动作] 关节 {joint_id} 摇摆 {rounds} 轮 (±{angle}°)...")
        for i in range(rounds):
            print(f"  第 {i + 1}/{rounds} 轮 — 左")
            self.mc.send_angle(joint_id, angle, speed)
            time.sleep(1)
            print(f"  第 {i + 1}/{rounds} 轮 — 右")
            self.mc.send_angle(joint_id, -angle, speed)
            time.sleep(1)
        # 回正
        self.mc.send_angle(joint_id, 0, speed)
        time.sleep(1)
        print("[动作] 摇摆完成 ✓")

    def scan_rotate(self, rounds: int = 3, speed: int = 50):
        """底座左右扫描旋转"""
        print(f"[动作] 扫描旋转 {rounds} 轮...")
        for i in range(rounds):
            print(f"  第 {i + 1}/{rounds} 轮 — 左转 60°")
            self.mc.send_angle(1, 60, speed)
            time.sleep(2)
            print(f"  第 {i + 1}/{rounds} 轮 — 右转 60°")
            self.mc.send_angle(1, -60, speed)
            time.sleep(2)
        # 回正
        self.mc.send_angle(1, 0, speed)
        time.sleep(1.5)
        print("[动作] 扫描完成 ✓")

    # ── 点头 / 摇头 ──────────────────────────────────

    def nod(self, rounds: int = 2, speed: int = 70):
        """点头动作（关节 4）"""
        print(f"[动作] 点头 {rounds} 轮...")
        # 先摆好预备姿态
        self.mc.send_angles([0, -50, 47, 0, 0, 0], 70)
        time.sleep(1)
        for i in range(rounds):
            print(f"  第 {i + 1}/{rounds} 轮")
            self.mc.send_angle(4, 13, speed)
            time.sleep(0.5)
            self.mc.send_angle(4, -20, speed)
            time.sleep(0.8)
            self.mc.send_angle(4, 13, speed)
            time.sleep(0.5)
        self.mc.send_angles([0, 0, 0, 0, 0, 0], speed)
        time.sleep(1.5)
        print("[动作] 点头完成 ✓")

    def shake_head(self, rounds: int = 2, speed: int = 80):
        """摇头动作（关节 5）"""
        print(f"[动作] 摇头 {rounds} 轮...")
        self.mc.send_angles([0, -50, 47, 0, 0, 0], 70)
        time.sleep(1)
        for i in range(rounds):
            print(f"  第 {i + 1}/{rounds} 轮")
            self.mc.send_angle(5, 30, speed)
            time.sleep(0.5)
            self.mc.send_angle(5, -30, speed)
            time.sleep(0.5)
        self.mc.send_angles([0, 0, 0, 0, 0, 0], speed)
        time.sleep(1.5)
        print("[动作] 摇头完成 ✓")

    # ── 单关节控制 ──────────────────────────────────

    def move_joint(self, joint_id: int, angle: float, speed: int = 50):
        """单独控制某个关节"""
        print(f"[动作] 关节 {joint_id} → {angle}°")
        self.mc.send_angle(joint_id, angle, speed)
        time.sleep(2)
        print("[动作] 移动完成 ✓")

    def print_angles(self):
        """打印当前所有关节角度"""
        angles = self.mc.get_angles()
        print(f"[状态] 当前关节角度: {angles}")
        return angles

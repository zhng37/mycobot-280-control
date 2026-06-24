"""
机械臂 Web 控制服务器
Flask + WebSocket 后端，为 myCobot 280 提供浏览器控制面板

启动方式: python web_server.py
访问地址: http://localhost:5000
"""

import json
import sys
import io
import threading
import traceback
from contextlib import contextmanager

from flask import Flask, render_template
from flask_sock import Sock

from robot_actions import RobotArm

# ── Flask 应用 ──────────────────────────────────────
app = Flask(__name__)
sock = Sock(app)

# ── 机械臂实例（全局单例）───────────────────────────
robot = RobotArm()
robot_lock = threading.Lock()


# ── stdout 捕获 ─────────────────────────────────────
@contextmanager
def capture_output(ws):
    """
    捕获 print 输出，同时打印到终端 + 通过 WebSocket 实时推送到前端。
    让用户在浏览器中看到和终端一样的日志。
    """
    old_stdout = sys.stdout
    buffer = io.StringIO()

    class TeeOutput:
        """双路输出：终端 + WebSocket"""
        def write(self, s):
            old_stdout.write(s)
            old_stdout.flush()
            buffer.write(s)
            if ws and s.strip():
                try:
                    ws.send(json.dumps({
                        "type": "log",
                        "message": s.strip()
                    }, ensure_ascii=False))
                except Exception:
                    pass

        def flush(self):
            old_stdout.flush()

    tee = TeeOutput()
    sys.stdout = tee
    try:
        yield buffer
    finally:
        sys.stdout = old_stdout


# ── 动作分发 ────────────────────────────────────────
def execute_action(action: str, params: dict) -> dict:
    """
    根据 action 名称调用 RobotArm 对应方法。
    所有方法加锁，确保同一时间只执行一个动作。
    """
    with robot_lock:
        try:
            # ── 连接管理 ─────────────────────────────
            if action == "connect":
                robot.connect()
                angles = robot.print_angles()
                return {"success": True, "connected": True, "angles": angles}

            elif action == "disconnect":
                robot.disconnect()
                return {"success": True, "connected": False, "angles": []}

            elif action == "get_status":
                if robot.mc:
                    try:
                        angles = robot.print_angles()
                        return {"success": True, "connected": True, "angles": angles}
                    except Exception:
                        return {"success": True, "connected": True, "angles": []}
                else:
                    return {"success": True, "connected": False, "angles": []}

            # ── 基础动作 ─────────────────────────────
            elif action == "reset":
                robot.reset(speed=params.get("speed", 50))
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            elif action == "rest_pose":
                robot.rest_pose(speed=params.get("speed", 50))
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            elif action == "observe_pose":
                robot.observe_pose(speed=params.get("speed", 50))
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            # ── 摇摆 / 扫描 ─────────────────────────
            elif action == "scan_rotate":
                robot.scan_rotate(
                    rounds=params.get("rounds", 3),
                    speed=params.get("speed", 50),
                )
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            elif action == "shake_joint":
                robot.shake_joint(
                    joint_id=params.get("joint_id", 2),
                    angle=params.get("angle", 50),
                    rounds=params.get("rounds", 3),
                    speed=params.get("speed", 50),
                )
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            # ── 表情动作 ─────────────────────────────
            elif action == "nod":
                robot.nod(
                    rounds=params.get("rounds", 2),
                    speed=params.get("speed", 70),
                )
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            elif action == "shake_head":
                robot.shake_head(
                    rounds=params.get("rounds", 2),
                    speed=params.get("speed", 80),
                )
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            # ── 单关节控制 ─────────────────────────
            elif action == "move_joint":
                robot.move_joint(
                    joint_id=params.get("joint_id", 1),
                    angle=params.get("angle", 0),
                    speed=params.get("speed", 50),
                )
                angles = robot.print_angles()
                return {"success": True, "angles": angles}

            else:
                return {"success": False, "error": f"未知动作: {action}"}

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "trace": traceback.format_exc(),
            }


# ── HTTP 路由 ───────────────────────────────────────
@app.route("/")
def index():
    """返回控制面板页面"""
    return render_template("index.html")


# ── WebSocket 路由 ──────────────────────────────────
@sock.route("/ws")
def ws_handler(ws):
    """
    WebSocket 长连接处理。
    接收 JSON 指令，执行动作，推送日志和结果。
    协议:
      请求 → {"action": "reset", "params": {...}}
      响应 ← {"type": "log", "message": "..."}
      响应 ← {"type": "result", "success": true, "angles": [...]}
      响应 ← {"type": "error", "message": "..."}
    """
    # 发送初始连接确认
    ws.send(json.dumps({"type": "ready", "connected": robot.mc is not None}))

    while True:
        try:
            data = ws.receive()
            if data is None:
                break

            cmd = json.loads(data)
            action = cmd.get("action", "")
            params = cmd.get("params", {})

            # 在执行期间捕获 print 输出，实时推送日志
            with capture_output(ws):
                result = execute_action(action, params)

            ws.send(json.dumps({
                "type": "result",
                **result,
            }, ensure_ascii=False))

        except json.JSONDecodeError:
            ws.send(json.dumps({
                "type": "error",
                "message": "无效的 JSON 数据",
            }))
        except Exception as e:
            try:
                ws.send(json.dumps({
                    "type": "error",
                    "message": str(e),
                }))
            except Exception:
                break


# ── 启动入口 ────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 50)
    print("   myCobot 280 Web 控制面板")
    print("=" * 50)
    print()
    print("  浏览器打开: http://localhost:5000")
    print("  按 Ctrl+C 退出")
    print()
    app.run(host="0.0.0.0", port=5000, debug=False)

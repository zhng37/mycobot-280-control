"""
使用方式:
  E:\anaconda3\env\edu\python.exe voice_control.py
"""

import os
import sys
import time
import base64
import queue
import threading
import re
import json
import traceback

import dashscope
import pyaudio
from dashscope.audio.qwen_omni import (
    OmniRealtimeConversation,
    OmniRealtimeCallback,
    MultiModality,
    AudioFormat,
)
from dashscope.audio.qwen_omni.omni_realtime import TranscriptionParams
from dashscope import Generation

from robot_actions import RobotArm

# ═══════════════════════════════════════════════════════════
#  配置
# ═══════════════════════════════════════════════════════════

ASR_MODEL = "qwen3-asr-flash-realtime"
WS_URL = "wss://dashscope.aliyuncs.com/api-ws/v1/realtime"
SAMPLE_RATE = 16000
CHUNK_DURATION_MS = 120
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION_MS / 1000)
FORMAT = pyaudio.paInt16
CHANNELS = 1
ASR_LANGUAGE = "zh"

# LLM 意图理解模型（快 + 便宜，足够做指令分类）
LLM_MODEL = "qwen-turbo"

API_KEY = os.environ.get("DASHSCOPE_API_KEY", "请在这里输入你的key")
if not API_KEY:
    print("[警告] 未设置 DASHSCOPE_API_KEY 环境变量")
    print("  请在终端执行: set DASHSCOPE_API_KEY=sk-你的密钥")
    print()

# ═══════════════════════════════════════════════════════════
#  LLM 意图解析器的 System Prompt
# ═══════════════════════════════════════════════════════════

SYSTEM_PROMPT = """你是一个机械臂控制助手。用户用自然语言说出指令，你需要理解意图，输出对应的动作 JSON。

## 可用的动作列表

| action | 说明 | 参数 |
|--------|------|------|
| reset | 所有关节回到 0° 归零复位 | 无 |
| rest_pose | 折叠收起，进入待机姿态 | 无 |
| observe_pose | 直立前倾，进入观测姿态 | 无 |
| scan_rotate | 底座左右扫描旋转 | rounds (int, 默认3, 即扫描几轮) |
| shake_joint | 指定关节左右摇摆 | joint_id (int 1~6, 默认2), angle (int, 默认50, 摇摆幅度), rounds (int, 默认3) |
| nod | 点头动作 | rounds (int, 默认2) |
| shake_head | 摇头动作 | rounds (int, 默认2) |
| move_joint | 单独控制某个关节转到指定角度 | joint_id (int 1~6, 关节编号), angle (int, 角度, 范围 -180~180) |
| print_angles | 查看/打印当前所有关节角度 | 无 |
| quit | 退出程序、结束、关闭 | 无 |

## 关节编号参考
- 关节1: 底座 (旋转)
- 关节2: 大臂 (前后)
- 关节3: 小臂 (前后)
- 关节4: 腕部 (上下)
- 关节5: 末端 (左右摆)
- 关节6: 末端旋转

## 输出格式

只输出纯 JSON，不要带任何 markdown 标记或解释文字：

{"action": "动作名", "params": {"参数": 值}, "reply": "简短的口头确认"}

- `reply` 是一句简短的中文确认，表示你理解了指令（如 "好的，归零复位"）
- 如果用户的话跟机械臂完全无关（聊天、问天气等），action 设为 "ignore"，reply 礼貌回应
- 如果用户的话模糊但有操作意图，选择最合理的动作并给出合适参数

## 示例

用户: "回原点"
输出: {"action": "reset", "params": {}, "reply": "好的，归零复位"}

用户: "把大臂抬起来45度"
输出: {"action": "move_joint", "params": {"joint_id": 2, "angle": 45}, "reply": "好的，大臂转到45度"}

用户: "帮我看看各个关节现在什么角度"
输出: {"action": "print_angles", "params": {}, "reply": "好的，正在查看当前角度"}

用户: "转五圈看看周围"
输出: {"action": "scan_rotate", "params": {"rounds": 5}, "reply": "好的，扫描5圈"}

用户: "不玩了关掉吧"
输出: {"action": "quit", "params": {}, "reply": "好的，正在退出，再见！"}

用户: "今天天气怎么样"
输出: {"action": "ignore", "params": {}, "reply": "抱歉，我只能控制机械臂，不知道天气如何哦"}"""


# ═══════════════════════════════════════════════════════════
#  LLM 意图解析器
# ═══════════════════════════════════════════════════════════

class LLMIntentParser:
    """用大模型理解用户自然语言 → 输出结构化动作指令"""

    def __init__(self, model: str = LLM_MODEL):
        self.model = model

    def parse(self, text: str) -> dict:
        """
        将用户语音文本发送给 LLM，返回解析后的动作字典。
        返回格式: {"action": "...", "params": {...}, "reply": "..."}
        解析失败返回 None。
        """
        try:
            response = Generation.call(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": text},
                ],
                result_format="message",
                temperature=0.1,          # 低温度，输出更稳定
                max_tokens=256,
            )

            if response.status_code != 200:
                print(f"  [LLM] 调用失败 (HTTP {response.status_code}): {response.message}")
                return None

            raw = response.output.choices[0].message.content.strip()
            print(f"  [LLM] 原始输出: {raw}")

            # 尝试解析 JSON（容错：去掉可能的 markdown 代码块标记）
            result = self._extract_json(raw)
            if result is None:
                print(f"  [LLM] JSON 解析失败，原始输出: {raw}")
                return None

            return result

        except Exception as e:
            print(f"  [LLM] 调用异常: {e}")
            return None

    @staticmethod
    def _extract_json(text: str) -> dict | None:
        """从 LLM 输出中提取 JSON 对象（容错处理）"""
        # 去掉 markdown 代码块
        text = text.strip()
        if text.startswith("```"):
            # 找到第一个换行后的内容，去掉结尾的 ```
            lines = text.split("\n")
            # 去掉首行 ```json 或 ```
            if lines[0].startswith("```"):
                lines = lines[1:]
            # 去掉末尾 ```
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)

        # 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 尝试用正则提取第一个 JSON 对象
        m = re.search(r'\{[^{}]*\}', text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except json.JSONDecodeError:
                pass

        return None


# ═══════════════════════════════════════════════════════════
#  ASR 回调 — 接收识别文本，直接入队
# ═══════════════════════════════════════════════════════════

class ASRCallback(OmniRealtimeCallback):
    """
    Qwen ASR WebSocket 回调。
    每次识别出完整句子后，将文本放入队列，
    由主线程交给 LLM 进行意图解析。
    """

    def __init__(self, text_queue: queue.Queue):
        super().__init__()
        self.text_queue = text_queue
        self.conversation = None       # 由外部注入
        self._current_stash = ""

    def on_open(self):
        print("[ASR] WebSocket 连接已建立 ✓")

    def on_close(self, code, msg):
        print(f"[ASR] WebSocket 已关闭 (code={code}, msg={msg})")

    def on_event(self, response):
        event_type = response.get("type", "")

        if event_type == "session.created":
            sid = response.get("session", {}).get("id", "?")
            print(f"[ASR] Session 已创建: {sid}")

        elif event_type == "session.updated":
            print("[ASR] Session 配置已更新 ✓")

        elif event_type == "input_audio_buffer.speech_started":
            print("\n🎤 检测到语音...")
            self._current_stash = ""

        elif event_type == "input_audio_buffer.speech_stopped":
            print("⏸  语音结束，等待最终识别...")

        elif event_type == "conversation.item.input_audio_transcription.text":
            stash = response.get("stash", "")
            if stash:
                self._current_stash = stash
                print(f"  💬 [进行中] {stash}", end="\r")

        elif event_type == "conversation.item.input_audio_transcription.completed":
            transcript = response.get("transcript", "").strip()
            if not transcript:
                return

            print(f"\n📝 识别文本: {transcript}")
            self.text_queue.put(transcript)

        elif event_type and "error" in event_type.lower():
            print(f"[ASR] 错误事件: {json.dumps(response, ensure_ascii=False)}")


# ═══════════════════════════════════════════════════════════
#  麦克风音频采集
# ═══════════════════════════════════════════════════════════

class MicrophoneStream:
    """PyAudio 麦克风采集线程"""

    def __init__(self, sample_rate=SAMPLE_RATE, chunk_size=CHUNK_SIZE):
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.audio_queue = queue.Queue(maxsize=200)
        self._pyaudio = None
        self._stream = None
        self._running = False

    def start(self):
        self._pyaudio = pyaudio.PyAudio()
        self._stream = self._pyaudio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=self.sample_rate,
            input=True,
            frames_per_buffer=self.chunk_size,
        )
        self._running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        print(f"[麦克风] 已启动 (采样率={self.sample_rate}Hz, 块大小={self.chunk_size})")

    def _capture_loop(self):
        while self._running:
            try:
                data = self._stream.read(self.chunk_size, exception_on_overflow=False)
                try:
                    self.audio_queue.put(data, block=False)
                except queue.Full:
                    try:
                        self.audio_queue.get_nowait()
                        self.audio_queue.put(data, block=False)
                    except queue.Empty:
                        pass
            except Exception as e:
                print(f"[麦克风] 读取错误: {e}")
                time.sleep(0.01)

    def stop(self):
        self._running = False
        if self._stream:
            self._stream.stop_stream()
            self._stream.close()
        if self._pyaudio:
            self._pyaudio.terminate()
        print("[麦克风] 已停止")

    def get_queue(self):
        return self.audio_queue


# ═══════════════════════════════════════════════════════════
#  语音控制主类
# ═══════════════════════════════════════════════════════════

class VoiceControlledRobot:
    """
    语音控制机械臂 — ASR + LLM 智能版。

    架构:
     麦克风 → audio_queue → ASR WebSocket → 识别文本
                                               ↓
                                         text_queue (每句完整文本)
                                               ↓
                                         主线程取出文本
                                               ↓
                                         LLMIntentParser.parse()
                                               ↓
                                    {"action": "reset", "params": {}, "reply": "..."}
                                               ↓
                                         _execute(action, params)
    """

    def __init__(self, api_key: str = None):
        self.api_key = api_key or API_KEY
        if not self.api_key:
            raise ValueError(
                "请设置 DASHSCOPE_API_KEY 环境变量或传入 api_key 参数\n"
                "获取 Key: https://help.aliyun.com/zh/model-studio/get-api-key"
            )

        os.environ["DASHSCOPE_API_KEY"] = self.api_key
        dashscope.api_key = self.api_key

        self.robot = RobotArm()
        self.text_queue = queue.Queue()      # 识别文本队列
        self.parser = LLMIntentParser()      # LLM 意图解析器
        self.mic = MicrophoneStream()

        self.conversation = None
        self.callback = None
        self._running = False
        self._sender_thread = None

    # ── 机械臂动作执行 ──────────────────────────────

    def _execute(self, action: str, params: dict):
        """根据 action 名称执行机械臂动作"""
        try:
            if action == "reset":
                self.robot.reset(speed=params.get("speed", 50))
            elif action == "rest_pose":
                self.robot.rest_pose(speed=params.get("speed", 50))
            elif action == "observe_pose":
                self.robot.observe_pose(speed=params.get("speed", 50))
            elif action == "scan_rotate":
                self.robot.scan_rotate(
                    rounds=params.get("rounds", 3),
                    speed=params.get("speed", 50),
                )
            elif action == "shake_joint":
                self.robot.shake_joint(
                    joint_id=params.get("joint_id", 2),
                    angle=params.get("angle", 50),
                    rounds=params.get("rounds", 3),
                    speed=params.get("speed", 50),
                )
            elif action == "nod":
                self.robot.nod(
                    rounds=params.get("rounds", 2),
                    speed=params.get("speed", 70),
                )
            elif action == "shake_head":
                self.robot.shake_head(
                    rounds=params.get("rounds", 2),
                    speed=params.get("speed", 80),
                )
            elif action == "move_joint":
                self.robot.move_joint(
                    joint_id=params.get("joint_id", 1),
                    angle=params.get("angle", 0),
                    speed=params.get("speed", 50),
                )
            elif action == "print_angles":
                self.robot.print_angles()
            elif action == "connect":
                self.robot.connect()
            elif action == "disconnect":
                self.robot.disconnect()
            else:
                print(f"[动作] 未知动作: {action}")
        except Exception as e:
            print(f"[动作] 执行失败: {e}")
            traceback.print_exc()

    # ── ASR 连接 ────────────────────────────────────

    def _start_asr(self):
        """建立 ASR WebSocket 连接并配置 Session"""
        self.callback = ASRCallback(self.text_queue)

        self.conversation = OmniRealtimeConversation(
            model=ASR_MODEL,
            url=WS_URL,
            callback=self.callback,
        )
        self.callback.conversation = self.conversation

        self.conversation.connect()

        self.conversation.update_session(
            output_modalities=[MultiModality.TEXT],
            input_audio_format=AudioFormat.PCM_16000HZ_MONO_16BIT,
            enable_turn_detection=True,
            turn_detection_type="server_vad",
            turn_detection_threshold=0.0,
            turn_detection_silence_duration_ms=400,
            enable_input_audio_transcription=True,
            transcription_params=TranscriptionParams(
                language=ASR_LANGUAGE,
                sample_rate=SAMPLE_RATE,
                input_audio_format="pcm",
            ),
        )

        print(f"[ASR] 模型: {ASR_MODEL}")
        print(f"[ASR] 语言: {ASR_LANGUAGE}")

    def _audio_sender_loop(self):
        """麦克风音频 → Base64 → ASR WebSocket"""
        audio_queue = self.mic.get_queue()
        while self._running:
            try:
                data = audio_queue.get(timeout=0.2)
                b64 = base64.b64encode(data).decode("utf-8")
                if self.conversation:
                    self.conversation.append_audio(b64)
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[音频发送] 错误: {e}")
                time.sleep(0.1)

    # ── 主循环 ─────────────────────────────────────

    def run(self):
        """启动语音控制主循环"""
        print()
        print("=" * 55)
        print("  🎤🤖 语音控制机械臂 — AI 智能理解版")
        print("=" * 55)
        print()
        print("  你可以用自然语言说话，不需要记固定指令！")
        print("  例如：")
        print("    「回原点」")
        print("    「把大臂抬到45度」")
        print("    「左右扫描看看」")
        print("    「来，点个头」")
        print("    「退出吧不玩了」")
        print()
        print(f"  LLM 模型: {LLM_MODEL}")
        print()

        # 1) 连接机械臂
        try:
            self.robot.connect()
        except Exception as e:
            print(f"[错误] 机械臂连接失败: {e}")
            print("请检查 IP 地址和网络后重试。")
            return

        # 2) 启动 ASR
        try:
            self._start_asr()
        except Exception as e:
            print(f"[错误] ASR 连接失败: {e}")
            print("请检查 DASHSCOPE_API_KEY 和网络连接。")
            self.robot.disconnect()
            return

        # 3) 启动麦克风
        self.mic.start()

        # 4) 启动音频发送线程
        self._running = True
        self._sender_thread = threading.Thread(
            target=self._audio_sender_loop, daemon=True
        )
        self._sender_thread.start()

        print()
        print("─" * 55)
        print("  🟢 系统就绪！请对着麦克风说任何话...")
        print("  说「退出」或按 Ctrl+C 结束程序")
        print("─" * 55)
        print()

        # 5) 主循环：取文本 → LLM 解析 → 执行动作
        try:
            while self._running:
                try:
                    text = self.text_queue.get(timeout=0.5)
                except queue.Empty:
                    continue

                # ── 交给 LLM 解析意图 ──
                print(f"\n🤔 正在理解: 「{text}」")
                print("-" * 40)
                result = self.parser.parse(text)

                if result is None:
                    print("  ❌ LLM 解析失败，请重试")
                    print("-" * 40)
                    continue

                action = result.get("action", "ignore")
                params = result.get("params", {})
                reply = result.get("reply", "")

                print(f"  💡 AI 回复: {reply}")

                if action == "ignore":
                    print(f"  ⏭ 非机械臂指令，已忽略")
                    print("-" * 40)
                    continue

                if action == "quit":
                    print("\n👋 收到退出指令，正在结束...")
                    break

                print(f"  ▶ 执行动作: {action} {params}")
                self._execute(action, params)
                print("-" * 40)
                print("  ✅ 完成，等待下一条指令...\n")

        except KeyboardInterrupt:
            print("\n\n⚠ 用户中断 (Ctrl+C)")

        finally:
            self._shutdown()

    def _shutdown(self):
        """清理资源"""
        self._running = False

        self.mic.stop()

        if self.conversation:
            try:
                self.conversation.end_session(timeout=5)
            except Exception:
                pass
            try:
                self.conversation.close()
            except Exception:
                pass
            print("[ASR] 会话已关闭")

        try:
            self.robot.disconnect()
        except Exception:
            pass

        print("👋 语音控制系统已退出")


# ═══════════════════════════════════════════════════════════
#  启动入口
# ═══════════════════════════════════════════════════════════

def main():
    try:
        controller = VoiceControlledRobot()
        controller.run()
    except ValueError as e:
        print(f"[致命错误] {e}")
        sys.exit(1)
    except Exception as e:
        print(f"[致命错误] 未预期的异常: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
